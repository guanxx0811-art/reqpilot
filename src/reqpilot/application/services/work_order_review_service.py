"""WorkOrderReviewService——Phase 10A-3 人工审核编排。

职责：
- 保存部分人工审核决定（不推进阶段）
- 校验每种决定类型的必填字段
- submission_id 幂等
- 完成审核并提交（校验全部决定 → 自动登记）
- 不包含具体的登记逻辑（委托给 WorkOrderRegistrationService）
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import (
    ReviewRunStatus,
    WorkOrderPhase,
    WorkOrderStatus,
)
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.requirements.entity import RequirementVersion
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
    edited_content: dict[str, object] | None = None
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
    ) -> SubmitDecisionsResult:
        """保存人工审核决定——支持部分保存，不推进阶段。

        submission_id 幂等：相同 submission_id 重复调用返回已有结果。
        """
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            # ── 校验阶段 ──
            if wo.phase is not WorkOrderPhase.HUMAN_REVIEW:
                raise ConflictError(f"当前阶段为 {wo.phase.value}，无法保存人工审核决定")

            # ── 校验当前有效 ReviewRun ──
            current_run_id = wo.current_review_run_id
            if current_run_id is None:
                raise ValidationError("没有当前有效的 ReviewRun")

            rev = uow.review_runs.get_by_id(project_id, current_run_id)
            if rev is None:
                raise NotFoundError(f"ReviewRun {current_run_id} 不存在")
            if rev.status is not ReviewRunStatus.COMPLETED:
                raise ConflictError("当前 ReviewRun 尚未完成")

            # ── 幂等检查 ──
            existing = uow.work_order_review_decisions.get_by_submission_id(
                project_id, work_order_id, submission_id
            )
            if existing:
                return SubmitDecisionsResult(
                    accepted_count=len(existing),
                    idempotent=True,
                    work_order_status=wo.status.value,
                    work_order_phase=wo.phase.value,
                )

            # ── 校验每条输入 ──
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
                )
                decisions.append(dec)

            # ── 批量写入 ──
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
                for r in reqs:
                    if r.created_by_review_run_id != current_run_id:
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
) -> WorkOrderReviewDecision:
    """从输入构建 WorkOrderReviewDecision 领域实体——含校验。"""
    decision_type = WorkOrderReviewDecisionType(input.decision)

    # 构建 edited_content（如适用）
    edited_version: RequirementVersion | None = None
    if decision_type is WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT:
        if input.edited_content is None:
            raise ValidationError("confirmed_after_edit 必须提供 edited_content")
        edited_version = _build_edited_version(
            project_id=project_id,
            requirement_id=input.requirement_id,
            data=input.edited_content,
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
        actor_id=actor_id,
        decided_at=decided_at,
    )


def _build_edited_version(
    project_id: UUID,
    requirement_id: UUID,
    data: dict[str, object],
) -> RequirementVersion:
    """从 API 传入的 dict 构建 RequirementVersion——用于 confirmed_after_edit 快照。"""
    from reqpilot.domain.enums import RequirementType, RiskLevel

    title = str(data.get("title", ""))
    if not title.strip():
        raise ValidationError("edited_content.title 不能为空")

    req_type_raw = str(data.get("requirement_type", "functional"))
    try:
        requirement_type = RequirementType(req_type_raw)
    except ValueError as err:
        raise ValidationError(f"无效的 requirement_type: {req_type_raw}") from err

    risk_raw = str(data.get("risk_level", "medium"))
    try:
        risk_level = RiskLevel(risk_raw)
    except ValueError as err:
        raise ValidationError(f"无效的 risk_level: {risk_raw}") from err

    return RequirementVersion(
        project_id=project_id,
        requirement_id=requirement_id,
        version_number=1,  # 占位，实际不使用此 version_number
        title=title,
        requirement_type=requirement_type,
        id=uuid4(),
        description=str(data.get("description", "")) if data.get("description") else None,
        user_role=str(data.get("user_role", "")) if data.get("user_role") else None,
        scenario=str(data.get("scenario", "")) if data.get("scenario") else None,
        expected_behavior=str(data.get("expected_behavior", ""))
        if data.get("expected_behavior")
        else None,
        business_rules=tuple(str(x) for x in data.get("business_rules", ())),  # type: ignore[attr-defined]
        acceptance_criteria=tuple(str(x) for x in data.get("acceptance_criteria", ())),  # type: ignore[attr-defined]
        risk_level=risk_level,
        confidence=float(data["confidence"]) if data.get("confidence") is not None else None,  # type: ignore[arg-type]
    )
