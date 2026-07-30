"""WorkOrderReviewDecision 领域实体测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from reqpilot.domain.enums import RequirementType
from reqpilot.domain.requirements.entity import RequirementVersion
from reqpilot.domain.work_orders.review_decision import (
    RegistryAction,
    WorkOrderReviewDecision,
    WorkOrderReviewDecisionType,
)


def _make_id():
    return uuid4()


class TestWorkOrderReviewDecisionConstruction:
    """基础构造与校验测试。"""

    def test_confirmed_minimal(self):
        """confirmed 只需要基本字段 + registry_action。"""
        dec = WorkOrderReviewDecision(
            project_id=_make_id(),
            work_order_id=_make_id(),
            review_run_id=_make_id(),
            requirement_id=_make_id(),
            decision=WorkOrderReviewDecisionType.CONFIRMED,
            registry_action=RegistryAction.CREATE_NEW,
            submission_id=_make_id(),
            decided_at=datetime.now(UTC),
        )
        assert dec.decision is WorkOrderReviewDecisionType.CONFIRMED

    def test_confirmed_after_edit_requires_content(self):
        """confirmed_after_edit 必须提供 edited_content。"""
        with pytest.raises(ValueError, match="edited_content"):
            WorkOrderReviewDecision(
                project_id=_make_id(),
                work_order_id=_make_id(),
                review_run_id=_make_id(),
                requirement_id=_make_id(),
                decision=WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT,
                registry_action=RegistryAction.CREATE_NEW,
                submission_id=_make_id(),
                decided_at=datetime.now(UTC),
            )

    def test_confirmed_after_edit_with_content(self):
        """confirmed_after_edit 提供 edited_content 后合法。"""
        content = RequirementVersion(
            project_id=_make_id(),
            requirement_id=_make_id(),
            version_number=1,
            title="修改后的需求标题",
            requirement_type=RequirementType.FUNCTIONAL,
        )
        dec = WorkOrderReviewDecision(
            project_id=_make_id(),
            work_order_id=_make_id(),
            review_run_id=_make_id(),
            requirement_id=_make_id(),
            decision=WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT,
            edited_content=content,
            registry_action=RegistryAction.CREATE_NEW,
            submission_id=_make_id(),
            decided_at=datetime.now(UTC),
        )
        assert dec.edited_content is content

    def test_clarification_requires_note(self):
        """clarification_required 必须填写 clarification_note。"""
        with pytest.raises(ValueError, match="clarification_note"):
            WorkOrderReviewDecision(
                project_id=_make_id(),
                work_order_id=_make_id(),
                review_run_id=_make_id(),
                requirement_id=_make_id(),
                decision=WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED,
                registry_action=RegistryAction.CREATE_NEW,
                submission_id=_make_id(),
                decided_at=datetime.now(UTC),
            )

    def test_clarification_with_note(self):
        """clarification_required 提供 clarification_note 后合法。"""
        dec = WorkOrderReviewDecision(
            project_id=_make_id(),
            work_order_id=_make_id(),
            review_run_id=_make_id(),
            requirement_id=_make_id(),
            decision=WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED,
            clarification_note="需要确认此项的具体实现方式",
            registry_action=RegistryAction.CREATE_NEW,
            submission_id=_make_id(),
            decided_at=datetime.now(UTC),
        )
        assert dec.clarification_note is not None

    def test_rejected_requires_reason(self):
        """rejected 必须填写 rejection_reason。"""
        with pytest.raises(ValueError, match="rejection_reason"):
            WorkOrderReviewDecision(
                project_id=_make_id(),
                work_order_id=_make_id(),
                review_run_id=_make_id(),
                requirement_id=_make_id(),
                decision=WorkOrderReviewDecisionType.REJECTED,
                submission_id=_make_id(),
                decided_at=datetime.now(UTC),
            )

    def test_rejected_no_registry_action(self):
        """rejected 不需要 registry_action。"""
        with pytest.raises(ValueError, match="不需要 registry_action"):
            WorkOrderReviewDecision(
                project_id=_make_id(),
                work_order_id=_make_id(),
                review_run_id=_make_id(),
                requirement_id=_make_id(),
                decision=WorkOrderReviewDecisionType.REJECTED,
                rejection_reason="需求描述不清晰",
                registry_action=RegistryAction.CREATE_NEW,
                submission_id=_make_id(),
                decided_at=datetime.now(UTC),
            )

    def test_update_existing_requires_target_id(self):
        """update_existing 必须提供 target_requirement_id。"""
        with pytest.raises(ValueError, match="target_requirement_id"):
            WorkOrderReviewDecision(
                project_id=_make_id(),
                work_order_id=_make_id(),
                review_run_id=_make_id(),
                requirement_id=_make_id(),
                decision=WorkOrderReviewDecisionType.CONFIRMED,
                registry_action=RegistryAction.UPDATE_EXISTING,
                submission_id=_make_id(),
                decided_at=datetime.now(UTC),
            )

    def test_update_existing_with_target(self):
        """update_existing 提供 target_requirement_id 后合法。"""
        target = _make_id()
        dec = WorkOrderReviewDecision(
            project_id=_make_id(),
            work_order_id=_make_id(),
            review_run_id=_make_id(),
            requirement_id=_make_id(),
            decision=WorkOrderReviewDecisionType.CONFIRMED,
            registry_action=RegistryAction.UPDATE_EXISTING,
            target_requirement_id=target,
            submission_id=_make_id(),
            decided_at=datetime.now(UTC),
        )
        assert dec.target_requirement_id == target

    def test_non_rejected_must_have_registry_action(self):
        """非 rejected 必须选择 registry_action。"""
        with pytest.raises(ValueError, match="registry_action"):
            WorkOrderReviewDecision(
                project_id=_make_id(),
                work_order_id=_make_id(),
                review_run_id=_make_id(),
                requirement_id=_make_id(),
                decision=WorkOrderReviewDecisionType.CONFIRMED,
                submission_id=_make_id(),
                decided_at=datetime.now(UTC),
            )


class TestWorkOrderReviewDecisionEnums:
    """枚举值测试。"""

    def test_all_decision_types(self):
        assert WorkOrderReviewDecisionType.CONFIRMED.value == "confirmed"
        assert WorkOrderReviewDecisionType.CONFIRMED_AFTER_EDIT.value == "confirmed_after_edit"
        assert WorkOrderReviewDecisionType.CLARIFICATION_REQUIRED.value == "clarification_required"
        assert WorkOrderReviewDecisionType.REJECTED.value == "rejected"

    def test_all_registry_actions(self):
        assert RegistryAction.CREATE_NEW.value == "create_new"
        assert RegistryAction.UPDATE_EXISTING.value == "update_existing"
        assert RegistryAction.NO_LONGER_APPLICABLE.value == "no_longer_applicable"
