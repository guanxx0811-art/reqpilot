"""WorkOrderRegistrationService——Phase 10A-3 需求登记编排。

职责：
- 校验所有 AI 候选均已决定
- 按决定类型分发登记：
  - confirmed → 使用 AI 内容创建/更新正式 Requirement
  - confirmed_after_edit → 使用修改后内容创建/更新正式 Requirement
  - clarification_required → 写入登记表，状态 NEEDS_CLARIFICATION
  - rejected → 保留审计，不写入登记表
- 登记动作（create_new / update_existing / no_longer_applicable）
- RequirementVersion 管理 + Evidence 复制
- 登记失败处理与幂等重试
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import (
    RequirementStatus,
    RiskLevel,
    WorkOrderPhase,
    WorkOrderStatus,
)
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.evidence.entity import RequirementVersionEvidence
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.domain.work_orders.review_decision import (
    RegistryAction,
    WorkOrderReviewDecision,
    WorkOrderReviewDecisionType,
)


@dataclass
class RegistrationResult:
    """登记操作的结果摘要。"""

    confirmed_count: int = 0
    confirmed_after_edit_count: int = 0
    clarification_required_count: int = 0
    rejected_count: int = 0
    create_new_count: int = 0
    update_existing_count: int = 0
    no_longer_applicable_count: int = 0
    failed_entries: list[dict[str, object]] = field(default_factory=list)
    work_order_status: str = ""
    work_order_phase: str = ""


class WorkOrderRegistrationService:
    """需求登记编排服务。不依赖 LangGraph、模型网关或 Qdrant。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ── 完成审核并提交（含自动登记）──

    def submit_and_register(self, project_id: UUID, work_order_id: UUID) -> RegistrationResult:
        """完成人工审核并自动记入需求登记表。"""
        decisions = self._validate_and_transition(project_id, work_order_id)
        result = self._register_all(project_id, work_order_id, decisions)
        self._finalize_status(project_id, work_order_id, result)
        return result

    # ── 重试登记 ──

    def retry_registration(self, project_id: UUID, work_order_id: UUID) -> RegistrationResult:
        """重新记入需求登记表——仅 REGISTRATION_FAILED 状态允许。"""
        uow = self._uow_factory()
        with uow:
            wo = self._assert_registration_retryable(uow, project_id, work_order_id)
            current_run_id = wo.current_review_run_id
            assert current_run_id is not None
            decisions = uow.work_order_review_decisions.list_by_review_run(
                project_id, current_run_id
            )
            uow.commit()

        result = self._register_all(project_id, work_order_id, decisions, retry=True)
        self._finalize_status(project_id, work_order_id, result)
        return result

    # ── 获取登记结果 ──

    def get_registration_result(self, project_id: UUID, work_order_id: UUID) -> dict[str, object]:
        """查看登记结果摘要。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            current_run_id = wo.current_review_run_id
            counts: dict[str, int] = {
                "confirmed": 0,
                "confirmed_after_edit": 0,
                "clarification_required": 0,
                "rejected": 0,
                "create_new": 0,
                "update_existing": 0,
                "no_longer_applicable": 0,
            }

            if current_run_id:
                decisions = uow.work_order_review_decisions.list_by_review_run(
                    project_id, current_run_id
                )
                for d in decisions:
                    counts[d.decision.value] = counts.get(d.decision.value, 0) + 1
                    if d.registry_action:
                        counts[d.registry_action.value] = counts.get(d.registry_action.value, 0) + 1

            uow.commit()
            return {
                "phase": wo.phase.value,
                "status": wo.status.value,
                "current_review_run_id": str(current_run_id) if current_run_id else None,
                "counts": counts,
            }

    # ── 内部：校验 + 阶段推进 ──

    def _validate_and_transition(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        """校验所有候选均有决定，推进阶段到 REGISTRATION_IN_PROGRESS，返回决定列表。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
            if wo.phase is not WorkOrderPhase.HUMAN_REVIEW:
                raise ConflictError(f"当前阶段为 {wo.phase.value}，无法完成审核")

            current_run_id = wo.current_review_run_id
            if current_run_id is None:
                raise ValidationError("没有当前有效的 ReviewRun")

            # 收集 AI 候选
            ai_reqs = uow.requirements.list_by_project(project_id, limit=500)
            ai_candidate_ids: set[UUID] = set()
            for r in ai_reqs:
                if r.created_by_review_run_id == current_run_id:
                    ai_candidate_ids.add(r.id)

            if not ai_candidate_ids:
                raise ValidationError("AI 候选列表为空，无法完成审核")

            # 收集已有决定
            decisions = uow.work_order_review_decisions.list_by_review_run(
                project_id, current_run_id
            )
            decided_ids: set[UUID] = {d.requirement_id for d in decisions}
            undecided = ai_candidate_ids - decided_ids
            if undecided:
                raise ValidationError(f"存在 {len(undecided)} 条未决定的 AI 候选，无法完成审核")

            # 推进阶段
            object.__setattr__(wo, "phase", WorkOrderPhase.REQUIREMENT_REGISTRATION)
            object.__setattr__(wo, "status", WorkOrderStatus.REGISTRATION_IN_PROGRESS)
            uow.work_orders.update(wo)
            uow.commit()

        return decisions

    def _finalize_status(
        self, project_id: UUID, work_order_id: UUID, result: RegistrationResult
    ) -> None:
        """根据登记结果更新工作单最终状态。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            if result.failed_entries:
                object.__setattr__(wo, "status", WorkOrderStatus.REGISTRATION_FAILED)
            else:
                object.__setattr__(wo, "status", WorkOrderStatus.COMPLETED)

            uow.work_orders.update(wo)
            uow.commit()

        result.work_order_status = (
            WorkOrderStatus.REGISTRATION_FAILED.value
            if result.failed_entries
            else WorkOrderStatus.COMPLETED.value
        )
        result.work_order_phase = WorkOrderPhase.REQUIREMENT_REGISTRATION.value

    @staticmethod
    def _assert_registration_retryable(
        uow: UnitOfWork, project_id: UUID, work_order_id: UUID
    ) -> WorkOrder:
        wo = uow.work_orders.get_by_id(project_id, work_order_id)
        if wo is None:
            raise NotFoundError(f"WorkOrder {work_order_id} 不存在")
        if wo.phase is not WorkOrderPhase.REQUIREMENT_REGISTRATION:
            raise ConflictError(f"当前阶段为 {wo.phase.value}，无法重试登记")
        if wo.status is not WorkOrderStatus.REGISTRATION_FAILED:
            raise ConflictError(f"当前状态为 {wo.status.value}，仅 REGISTRATION_FAILED 可重试")
        if wo.current_review_run_id is None:
            raise ValidationError("没有当前有效的 ReviewRun")
        return wo

    # ── 内部：逐条登记 ──

    def _register_all(
        self,
        project_id: UUID,
        work_order_id: UUID,
        decisions: list[WorkOrderReviewDecision],
        retry: bool = False,
    ) -> RegistrationResult:
        """逐条执行登记——每条在独立事务中处理，部分失败不阻塞其他条目。"""
        result = RegistrationResult()
        for dec in decisions:
            try:
                self._register_one(project_id, dec, result, retry)
            except Exception as e:
                result.failed_entries.append(
                    {
                        "requirement_id": str(dec.requirement_id),
                        "error": str(e),
                    }
                )
        return result

    def _register_one(
        self,
        project_id: UUID,
        dec: WorkOrderReviewDecision,
        result: RegistrationResult,
        retry: bool,
    ) -> None:
        dt = dec.decision

        if dt is WorkOrderReviewDecisionType.REJECTED:
            result.rejected_count += 1
            self._mark_ai_status(project_id, dec.requirement_id, RequirementStatus.REJECTED)
            return

        if dt is WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED:
            result.clarification_required_count += 1
        elif dt is WorkOrderReviewDecisionType.CONFIRMED:
            result.confirmed_count += 1
        elif dt is WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT:
            result.confirmed_after_edit_count += 1

        self._dispatch_registry_action(project_id, dec, result, retry)

    def _dispatch_registry_action(
        self,
        project_id: UUID,
        dec: WorkOrderReviewDecision,
        result: RegistrationResult,
        retry: bool,
    ) -> None:
        action = dec.registry_action
        if action is RegistryAction.CREATE_NEW:
            result.create_new_count += 1
            self._create_new(project_id, dec, retry)
        elif action is RegistryAction.UPDATE_EXISTING:
            result.update_existing_count += 1
            self._update_existing(project_id, dec, retry)
        elif action is RegistryAction.NO_LONGER_APPLICABLE:
            result.no_longer_applicable_count += 1
            self._no_longer_applicable(project_id, dec, retry)

    # ── create_new ──

    def _create_new(self, project_id: UUID, dec, retry: bool) -> None:  # type: ignore[no-untyped-def]
        uow = self._uow_factory()
        with uow:
            if retry:
                existing = uow.requirements.find_by_origin_key(
                    project_id, dec.review_run_id, f"REG_{str(dec.id)[:12]}"
                )
                if existing and existing.status not in (
                    RequirementStatus.DRAFT,
                    RequirementStatus.REJECTED,
                ):
                    uow.commit()
                    return

            ai_version = self._get_content(uow, project_id, dec)
            target_status = (
                RequirementStatus.NEEDS_CLARIFICATION
                if dec.decision is WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED
                else RequirementStatus.CONFIRMED
            )

            formal_req = Requirement(
                project_id=project_id,
                origin_key=f"REG_{str(dec.id)[:12]}",
                created_by_review_run_id=dec.review_run_id,
                status=target_status,
            )
            formal_version = RequirementVersion(
                project_id=project_id,
                requirement_id=formal_req.id,
                version_number=1,
                title=ai_version.title,
                requirement_type=ai_version.requirement_type,
                id=uuid4(),
                review_run_id=dec.review_run_id,
                description=ai_version.description,
                user_role=ai_version.user_role,
                scenario=ai_version.scenario,
                expected_behavior=ai_version.expected_behavior,
                business_rules=ai_version.business_rules,
                acceptance_criteria=ai_version.acceptance_criteria,
                risk_level=ai_version.risk_level,
                confidence=ai_version.confidence,
            )
            created_req, created_version = uow.requirements.create_with_initial_version(
                formal_req, formal_version
            )
            self._copy_evidence(uow, project_id, ai_version.id, created_version.id)
            self._persist_ai_status(uow, project_id, dec.requirement_id, target_status)
            uow.commit()

    # ── update_existing ──

    def _update_existing(self, project_id: UUID, dec, retry: bool) -> None:  # type: ignore[no-untyped-def]
        target_id = dec.target_requirement_id
        if target_id is None:
            raise ValidationError("update_existing 必须提供 target_requirement_id")

        uow = self._uow_factory()
        with uow:
            target = uow.requirements.get_by_id(project_id, target_id)
            if target is None:
                raise NotFoundError(f"目标 Requirement {target_id} 不存在或不属于此项目")

            if retry and target.status is RequirementStatus.SUPERSEDED:
                uow.commit()
                return

            ai_version = self._get_content(uow, project_id, dec)
            target_status = (
                RequirementStatus.NEEDS_CLARIFICATION
                if dec.decision is WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED
                else RequirementStatus.CONFIRMED
            )

            # ── 保存当前版本 ID（append_version 前）──
            old_current_version = uow.requirements.get_current_version(project_id, target_id)

            new_version = RequirementVersion(
                project_id=project_id,
                requirement_id=target_id,
                version_number=target.current_version + 1,
                title=ai_version.title,
                requirement_type=ai_version.requirement_type,
                id=uuid4(),
                review_run_id=dec.review_run_id,
                description=ai_version.description,
                user_role=ai_version.user_role,
                scenario=ai_version.scenario,
                expected_behavior=ai_version.expected_behavior,
                business_rules=ai_version.business_rules,
                acceptance_criteria=ai_version.acceptance_criteria,
                risk_level=ai_version.risk_level,
                confidence=ai_version.confidence,
            )
            appended = uow.requirements.append_version(new_version)

            # ── 从明确获取的旧版本复制 Evidence ──
            if old_current_version is not None:
                old_links = uow.evidence.list_for_requirement_version(
                    project_id, old_current_version.id
                )
                if old_links:
                    new_links = [
                        RequirementVersionEvidence(
                            project_id=project_id,
                            requirement_version_id=appended.id,
                            evidence_id=ev.id,
                            relation=rel,
                        )
                        for ev, rel in old_links
                    ]
                    uow.evidence.link_to_requirement_version(project_id, appended.id, new_links)

            # 标记目标 Requirement 状态
            # 注意：append_version 已将 current_version 更新为 new_version.version_number，
            # 必须同步内存中的 target 对象，否则后续 update 会写回旧值
            object.__setattr__(target, "status", target_status)
            object.__setattr__(target, "current_version", appended.version_number)
            uow.requirements.update(target)

            # 标记 AI 候选
            self._persist_ai_status(uow, project_id, dec.requirement_id, target_status)
            uow.commit()

    # ── no_longer_applicable ──

    def _no_longer_applicable(self, project_id: UUID, dec, retry: bool) -> None:  # type: ignore[no-untyped-def]
        target_id = dec.target_requirement_id
        if target_id is None:
            raise ValidationError("no_longer_applicable 必须提供 target_requirement_id")

        uow = self._uow_factory()
        with uow:
            target = uow.requirements.get_by_id(project_id, target_id)
            if target is None:
                raise NotFoundError(f"目标 Requirement {target_id} 不存在或不属于此项目")
            if retry and target.status is RequirementStatus.SUPERSEDED:
                uow.commit()
                return

            all_versions = uow.requirements.list_versions(project_id, target_id)
            old_version = all_versions[0] if all_versions else None

            if old_version:
                no_longer_version = RequirementVersion(
                    project_id=project_id,
                    requirement_id=target_id,
                    version_number=target.current_version + 1,
                    title=f"[本版本不再适用] {old_version.title}",
                    requirement_type=old_version.requirement_type,
                    id=uuid4(),
                    review_run_id=dec.review_run_id,
                    description=(f"工作单 {dec.work_order_id} 审核决定：本版本不再适用。"),
                    risk_level=RiskLevel.LOW,
                )
                appended_nla = uow.requirements.append_version(no_longer_version)
                object.__setattr__(target, "current_version", appended_nla.version_number)

            object.__setattr__(target, "status", RequirementStatus.SUPERSEDED)
            uow.requirements.update(target)

            self._persist_ai_status(
                uow, project_id, dec.requirement_id, RequirementStatus.SUPERSEDED
            )
            uow.commit()

    # ── 辅助方法 ──

    def _get_content(self, uow: UnitOfWork, project_id: UUID, dec: object) -> RequirementVersion:
        """获取登记内容源。"""
        if dec.decision is WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT:  # type: ignore[attr-defined]
            if dec.edited_content is not None:  # type: ignore[attr-defined]
                return dec.edited_content  # type: ignore[return-value,attr-defined]
        current_v = uow.requirements.get_current_version(project_id, dec.requirement_id)
        if current_v is None:
            raise NotFoundError(f"AI 候选 {dec.requirement_id} 没有 RequirementVersion")
        return current_v

    def _copy_evidence(
        self, uow: UnitOfWork, project_id: UUID, src_version_id: UUID, dst_version_id: UUID
    ) -> None:
        try:
            existing_links = uow.evidence.list_for_requirement_version(project_id, src_version_id)
            if existing_links:
                new_links = [
                    RequirementVersionEvidence(
                        project_id=project_id,
                        requirement_version_id=dst_version_id,
                        evidence_id=ev.id,
                        relation=rel,
                    )
                    for ev, rel in existing_links
                ]
                uow.evidence.link_to_requirement_version(project_id, dst_version_id, new_links)
        except Exception:
            pass

    def _mark_ai_status(
        self, project_id: UUID, requirement_id: UUID, status: RequirementStatus
    ) -> None:
        uow = self._uow_factory()
        with uow:
            self._persist_ai_status(uow, project_id, requirement_id, status)
            uow.commit()

    @staticmethod
    def _persist_ai_status(
        uow: UnitOfWork, project_id: UUID, requirement_id: UUID, status: RequirementStatus
    ) -> None:
        req = uow.requirements.get_by_id(project_id, requirement_id)
        if req is not None:
            object.__setattr__(req, "status", status)
            uow.requirements.update(req)
