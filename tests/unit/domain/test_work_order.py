"""WorkOrder 领域实体测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.work_orders.entity import WorkOrder


class TestWorkOrderConstruction:
    def test_minimal_valid(self) -> None:
        wo = WorkOrder(project_id=uuid4(), name="测试工作单", original_requirement="需求描述")
        assert isinstance(wo.id, UUID)
        assert isinstance(wo.family_id, UUID)
        assert wo.workflow_version == 1
        assert wo.phase is WorkOrderPhase.DOCUMENT_PREPARATION
        assert wo.status is WorkOrderStatus.DRAFT
        assert wo.user_business_version is None
        assert wo.background is None
        assert wo.ai_review_goal is None
        assert wo.source_work_order_id is None
        assert wo.current_review_run_id is None

    def test_name_stripped(self) -> None:
        wo = WorkOrder(project_id=uuid4(), name="  测试  ", original_requirement="需求")
        assert wo.name == "测试"

    def test_name_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="name"):
            WorkOrder(project_id=uuid4(), name="   ", original_requirement="需求")

    def test_name_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="name"):
            WorkOrder(project_id=uuid4(), name="x" * 201, original_requirement="需求")

    def test_original_requirement_stripped(self) -> None:
        wo = WorkOrder(project_id=uuid4(), name="测试", original_requirement="  需求内容  ")
        assert wo.original_requirement == "需求内容"

    def test_original_requirement_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="original_requirement"):
            WorkOrder(project_id=uuid4(), name="测试", original_requirement="  ")

    def test_user_business_version_blank_becomes_none(self) -> None:
        wo = WorkOrder(
            project_id=uuid4(), name="测试", original_requirement="需求", user_business_version="  "
        )
        assert wo.user_business_version is None

    def test_user_business_version_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="user_business_version"):
            WorkOrder(
                project_id=uuid4(),
                name="测试",
                original_requirement="需求",
                user_business_version="x" * 101,
            )

    def test_background_blank_becomes_none(self) -> None:
        wo = WorkOrder(
            project_id=uuid4(), name="测试", original_requirement="需求", background="  "
        )
        assert wo.background is None

    def test_ai_review_goal_blank_becomes_none(self) -> None:
        wo = WorkOrder(
            project_id=uuid4(), name="测试", original_requirement="需求", ai_review_goal="  "
        )
        assert wo.ai_review_goal is None

    def test_explicit_phase_and_status(self) -> None:
        wo = WorkOrder(
            project_id=uuid4(),
            name="测试",
            original_requirement="需求",
            phase=WorkOrderPhase.HUMAN_REVIEW,
            status=WorkOrderStatus.AWAITING_HUMAN_REVIEW,
        )
        assert wo.phase is WorkOrderPhase.HUMAN_REVIEW
        assert wo.status is WorkOrderStatus.AWAITING_HUMAN_REVIEW

    def test_project_id_must_be_uuid(self) -> None:
        with pytest.raises(ValueError, match="project_id"):
            WorkOrder(project_id="not-uuid", name="测试", original_requirement="需求")  # type: ignore[arg-type]

    def test_workflow_version_must_be_int(self) -> None:
        with pytest.raises(ValueError, match="workflow_version"):
            WorkOrder(
                project_id=uuid4(),
                name="测试",
                original_requirement="需求",
                workflow_version="1",  # type: ignore[arg-type]
            )

    def test_workflow_version_minimum(self) -> None:
        with pytest.raises(ValueError, match="workflow_version"):
            WorkOrder(
                project_id=uuid4(),
                name="测试",
                original_requirement="需求",
                workflow_version=0,
            )

    def test_phase_must_be_enum(self) -> None:
        with pytest.raises(ValueError, match="phase"):
            WorkOrder(project_id=uuid4(), name="测试", original_requirement="需求", phase="bad")  # type: ignore[arg-type]

    def test_status_must_be_enum(self) -> None:
        with pytest.raises(ValueError, match="status"):
            WorkOrder(project_id=uuid4(), name="测试", original_requirement="需求", status="bad")  # type: ignore[arg-type]


class TestWorkOrderFamily:
    def test_family_id_is_generated(self) -> None:
        wo1 = WorkOrder(project_id=uuid4(), name="A", original_requirement="需求")
        wo2 = WorkOrder(project_id=uuid4(), name="B", original_requirement="需求")
        assert wo1.family_id != wo2.family_id

    def test_explicit_family_id_accepted(self) -> None:
        fid = uuid4()
        wo = WorkOrder(project_id=uuid4(), name="测试", original_requirement="需求", family_id=fid)
        assert wo.family_id == fid


class TestWorkOrderEnums:
    def test_is_terminal(self) -> None:
        assert WorkOrderStatus.COMPLETED.is_terminal is True
        assert WorkOrderStatus.CANCELLED.is_terminal is True
        assert WorkOrderStatus.DRAFT.is_terminal is False

    def test_is_incomplete(self) -> None:
        assert WorkOrderStatus.DRAFT.is_incomplete is True
        assert WorkOrderStatus.AI_REVIEW_QUEUED.is_incomplete is True
        assert WorkOrderStatus.COMPLETED.is_incomplete is False
