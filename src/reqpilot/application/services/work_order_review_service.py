"""WorkOrderReviewService——Phase 10A-3 人工审核编排。

职责：
- 保存部分人工审核决定（不推进阶段）
- 校验每种决定类型的必填字段
- submission_id 幂等（DB unique constraint + payload fingerprint）
- 完成审核并提交（校验全部决定 → 自动登记）
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import (
    ReviewRunStatus,
    WorkOrderPhase,
    WorkOrderStatus,
)
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.requirements.entity import RequirementVersion
from reqpilot.domain.work_orders.edited_content_snapshot import EditedContentSnapshot
from reqpilot.domain.work_orders.review_decision import (
    RegistryAction,
    WorkOrderReviewDecision,
    WorkOrderReviewDecisionType,
)


@dataclass
class ReviewDecisionInput:
    """单条审核决定的输入 DTO。"""

    requirement_id: UUID
    decision: str  # WorkOrderReviewDecisionType value
    edited_content_snapshot: EditedContentSnapshot | None = None
    clarification_note: str | None = None
    rejection_reason: str | None = None
    registry_action: str | None = None  # RegistryAction value
    target_requirement_id: UUID | None = None
    comment: str | None = None


@dataclass
class SubmitDecisionsResult:
    accepted_count: int
    idempotent: bool
    work_order_status: str
    work_order_phase: str


@dataclass
class RegistrationResult:
    """登记操作的结果摘要。"""

    confirmed_count: int
    confirmed_after_edit_count: int
    clarification_required_count: int
    rejected_count: int
    create_new_count: int
    update_existing_count: int
    no_longer_applicable_count: int
    failed_entries: list[dict[str, object]]  # {requirement_id, error}
    work_order_status: str
    work_order_phase: str


class WorkOrderReviewService:
    """人工审核服务。

    不依赖 LangGraph、模型网关或 Qdrant。
    """

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ── 保存审核决定（部分保存）──

    def save_decisions(
        self,
        project_id: UUID,
        work_order_id: UUID,
        decisions_input: list[ReviewDecisionInput],
        submission_id: UUID,
        actor_id: str | None = None,
        expected_row_version: int | None = None,
        lock_token: str | None = None,
    ) -> SubmitDecisionsResult:
        """保存人工审核决定——支持部分保存，不推进阶段。

        批次幂等：通过 work_order_review_submissions header 保证。
        - 相同 submission_id + 相同 payload → 幂等返回
        - 相同 submission_id + 不同 payload → 409 Conflict
        - 并发安全：DB UNIQUE(project_id, work_order_id, review_run_id, submission_id)
        """
        # ── 计算规范化指纹 ──
        canonical = _canonicalize_inputs(decisions_input)
        fingerprint = _compute_fingerprint(canonical)

        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            # 10A-4: concurrency verification
            from reqpilot.application.services.work_order_ai_service import _verify_concurrency

            _verify_concurrency(uow, wo, expected_row_version, lock_token, work_order_id)

            if wo.phase is not WorkOrderPhase.HUMAN_REVIEW:
                raise ConflictError(f"当前阶段为 {wo.phase.value}，无法保存人工审核决定")

            current_run_id = wo.current_review_run_id
            if current_run_id is None:
                raise ValidationError("没有当前有效的 ReviewRun")

            rev = uow.review_runs.get_by_id(project_id, current_run_id)
            if rev is None:
                raise NotFoundError(f"ReviewRun {current_run_id} 不存在")
            if rev.status is not ReviewRunStatus.COMPLETED:
                raise ConflictError("当前 ReviewRun 尚未完成")

            # ── 批次幂等：预查询 submission header ──
            from reqpilot.domain.work_orders.review_submission import (
                SubmissionType,
                WorkOrderReviewSubmission,
            )

            existing_header = uow.work_order_review_submissions.get_by_submission_id(
                project_id, work_order_id, current_run_id, submission_id
            )
            if existing_header is not None:
                if existing_header.payload_fingerprint != fingerprint:
                    raise ConflictError(f"submission_id {submission_id} 已存在但 payload 不同")
                # 指纹相同 → 幂等返回
                existing_decisions = uow.work_order_review_decisions.get_by_submission_id(
                    project_id, work_order_id, submission_id
                )
                return SubmitDecisionsResult(
                    accepted_count=len(existing_decisions),
                    idempotent=True,
                    work_order_status=wo.status.value,
                    work_order_phase=wo.phase.value,
                )

            # ── 创建 submission header + decisions（同一事务）──
            submission_header = WorkOrderReviewSubmission(
                project_id=project_id,
                work_order_id=work_order_id,
                review_run_id=current_run_id,
                submission_id=submission_id,
                submission_type=SubmissionType.SAVE_DECISIONS,
                payload_fingerprint=fingerprint,
                decisions_count=len(decisions_input),
                actor_id=actor_id,
            )
            uow.work_order_review_submissions.create(submission_header)

            # ── 校验每条输入 + 构建决定（同一事务内）──
            decided_at = datetime.now(UTC)
            decisions: list[WorkOrderReviewDecision] = []
            for inp in decisions_input:
                dec = _build_decision(
                    project_id=project_id,
                    work_order_id=work_order_id,
                    review_run_id=current_run_id,
                    input=inp,
                    submission_id=submission_id,
                    actor_id=actor_id,
                    decided_at=decided_at,
                    payload_fingerprint=fingerprint,
                )
                decisions.append(dec)

            uow.work_order_review_decisions.create_batch(decisions)

            # ── 推进状态（仅首次保存时）──
            if wo.status is WorkOrderStatus.AWAITING_HUMAN_REVIEW:
                object.__setattr__(wo, "status", WorkOrderStatus.HUMAN_REVIEW_IN_PROGRESS)
                uow.work_orders.update(wo)

            uow.commit()
            return SubmitDecisionsResult(
                accepted_count=len(decisions),
                idempotent=False,
                work_order_status=wo.status.value,
                work_order_phase=wo.phase.value,
            )

    # ── 获取审核详情 ──

    def get_review_detail(self, project_id: UUID, work_order_id: UUID) -> dict[str, object]:
        """获取人工审核详情：当前候选、已保存决定。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            current_run_id = wo.current_review_run_id
            ai_candidates: list[dict[str, object]] = []
            saved_decisions: list[dict[str, object]] = []

            if current_run_id is not None:
                # 获取 AI 候选
                reqs = uow.requirements.list_by_project(project_id, limit=500)
                from reqpilot.application.services.work_order_ai_service import _is_review_candidate

                for r in reqs:
                    if r.created_by_review_run_id != current_run_id:
                        continue
                    if not _is_review_candidate(r.origin_key):
                        continue
                    current_v = uow.requirements.get_current_version(project_id, r.id)
                    ai_candidates.append(
                        {
                            "requirement_id": str(r.id),
                            "origin_key": r.origin_key,
                            "status": r.status.value,
                            "title": current_v.title if current_v else "",
                            "description": current_v.description if current_v else None,
                            "requirement_type": (
                                current_v.requirement_type.value if current_v else ""
                            ),
                        }
                    )

                # 获取已保存决定
                decisions = uow.work_order_review_decisions.list_by_review_run(
                    project_id, current_run_id
                )
                for d in decisions:
                    ec = None
                    if d.edited_content is not None:
                        snapshot = EditedContentSnapshot.from_requirement_version(d.edited_content)
                        ec = snapshot.model_dump(mode="json")
                    saved_decisions.append(
                        {
                            "requirement_id": str(d.requirement_id),
                            "decision": d.decision.value,
                            "registry_action": (
                                d.registry_action.value if d.registry_action else None
                            ),
                            "target_requirement_id": (
                                str(d.target_requirement_id) if d.target_requirement_id else None
                            ),
                            "clarification_note": d.clarification_note,
                            "rejection_reason": d.rejection_reason,
                            "comment": d.comment,
                            "edited_content": ec,
                            "decided_at": d.decided_at.isoformat() if d.decided_at else None,
                        }
                    )

            uow.commit()
            return {
                "phase": wo.phase.value,
                "status": wo.status.value,
                "current_review_run_id": str(current_run_id) if current_run_id else None,
                "ai_candidates": ai_candidates,
                "saved_decisions": saved_decisions,
            }


def _build_decision(
    project_id: UUID,
    work_order_id: UUID,
    review_run_id: UUID,
    input: ReviewDecisionInput,
    submission_id: UUID,
    actor_id: str | None,
    decided_at: datetime,
    payload_fingerprint: str = "",
) -> WorkOrderReviewDecision:
    """从输入构建 WorkOrderReviewDecision 领域实体——含校验。"""
    decision_type = WorkOrderReviewDecisionType(input.decision)

    # 构建 edited_content（如适用）
    edited_version: RequirementVersion | None = None
    if decision_type is WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT:
        if input.edited_content_snapshot is None:
            raise ValidationError("confirmed_after_edit 必须提供 edited_content")
        edited_version = input.edited_content_snapshot.to_requirement_version(
            project_id=project_id,
            requirement_id=input.requirement_id,
        )

    # 解析 registry_action
    registry_action: RegistryAction | None = None
    if decision_type is not WorkOrderReviewDecisionType.REJECTED:
        if input.registry_action is None:
            raise ValidationError(f"{input.decision} 必须选择 registry_action")
        registry_action = RegistryAction(input.registry_action)
        if registry_action in (RegistryAction.UPDATE_EXISTING, RegistryAction.NO_LONGER_APPLICABLE):
            if input.target_requirement_id is None:
                raise ValidationError(f"{input.registry_action} 必须提供 target_requirement_id")

    return WorkOrderReviewDecision(
        project_id=project_id,
        work_order_id=work_order_id,
        review_run_id=review_run_id,
        requirement_id=input.requirement_id,
        decision=decision_type,
        edited_content=edited_version,
        clarification_note=input.clarification_note,
        rejection_reason=input.rejection_reason,
        registry_action=registry_action,
        target_requirement_id=input.target_requirement_id,
        comment=input.comment,
        submission_id=submission_id,
        payload_fingerprint=payload_fingerprint,
        actor_id=actor_id,
        decided_at=decided_at,
    )


# ── Payload fingerprinting ──


def _canonicalize_inputs(inputs: list[ReviewDecisionInput]) -> list[dict[str, object]]:
    """将输入规范化为稳定的 JSON 可比结构。"""
    result: list[dict[str, object]] = []
    for inp in sorted(inputs, key=lambda x: str(x.requirement_id)):
        entry: dict[str, object] = {
            "requirement_id": str(inp.requirement_id),
            "decision": inp.decision,
        }
        if inp.registry_action:
            entry["registry_action"] = inp.registry_action
        if inp.target_requirement_id:
            entry["target_requirement_id"] = str(inp.target_requirement_id)
        if inp.clarification_note:
            entry["clarification_note"] = inp.clarification_note
        if inp.rejection_reason:
            entry["rejection_reason"] = inp.rejection_reason
        if inp.edited_content_snapshot:
            entry["edited_content"] = inp.edited_content_snapshot.model_dump(
                exclude_none=True, mode="json"
            )
        result.append(entry)
    return result


def _compute_fingerprint(canonical: list[dict[str, object]]) -> str:
    """计算规范化 payload 的 SHA-256 指纹。"""
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
