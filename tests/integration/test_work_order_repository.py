"""WorkOrderRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)


def test_create_and_get(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test"))

    wo = WorkOrder(
        id=uuid4(),
        project_id=project.id,
        family_id=uuid4(),
        workflow_version=1,
        name="测试工作单",
        original_requirement="需求内容",
    )
    created = wo_repo.create(wo)
    assert created.id == wo.id
    assert created.phase is WorkOrderPhase.DOCUMENT_PREPARATION
    assert created.status is WorkOrderStatus.DRAFT

    fetched = wo_repo.get_by_id(project.id, wo.id)
    assert fetched is not None
    assert fetched.name == "测试工作单"


def test_get_nonexistent_returns_none(db_session: object) -> None:
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    assert wo_repo.get_by_id(uuid4(), uuid4()) is None


def test_cross_project_not_found(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]

    p1 = proj_repo.create(Project(name="p1"))
    p2 = proj_repo.create(Project(name="p2"))

    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=p1.id,
            family_id=uuid4(),
            workflow_version=1,
            name="测试",
            original_requirement="需求",
        )
    )
    # 用 p2 的 project_id 查 p1 的工作单 → None
    assert wo_repo.get_by_id(p2.id, wo.id) is None


def test_list_by_project(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]

    p1 = proj_repo.create(Project(name="p1"))
    p2 = proj_repo.create(Project(name="p2"))

    wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=p1.id,
            family_id=uuid4(),
            workflow_version=1,
            name="A",
            original_requirement="需求",
        )
    )
    wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=p1.id,
            family_id=uuid4(),
            workflow_version=1,
            name="B",
            original_requirement="需求",
        )
    )
    wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=p2.id,
            family_id=uuid4(),
            workflow_version=1,
            name="C",
            original_requirement="需求",
        )
    )

    p1_list = wo_repo.list_by_project(p1.id)
    assert len(p1_list) == 2

    p2_list = wo_repo.list_by_project(p2.id)
    assert len(p2_list) == 1


def test_get_next_workflow_version(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test"))
    fid = uuid4()

    # 空族返回 1
    assert wo_repo.get_next_workflow_version(fid) == 1

    # 插入 V1（completed）、V2（completed）
    for v in (1, 2):
        wo_repo.create(
            WorkOrder(
                id=uuid4(),
                project_id=project.id,
                family_id=fid,
                workflow_version=v,
                name=f"V{v}",
                original_requirement="需求",
                status=WorkOrderStatus.COMPLETED,
            )
        )
    assert wo_repo.get_next_workflow_version(fid) == 3


def test_update_work_order(db_session: object) -> None:
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test"))

    wo = wo_repo.create(
        WorkOrder(
            id=uuid4(),
            project_id=project.id,
            family_id=uuid4(),
            workflow_version=1,
            name="原始名称",
            original_requirement="需求",
        )
    )

    # 模拟修改字段
    wo_updated = WorkOrder(
        id=wo.id,
        project_id=wo.project_id,
        family_id=wo.family_id,
        workflow_version=wo.workflow_version,
        name="修改后名称",
        original_requirement="修改后需求",
        user_business_version="v2.0",
        background="新背景",
        ai_review_goal="新目标",
        phase=WorkOrderPhase.AI_REVIEW,
        status=WorkOrderStatus.AI_REVIEW_QUEUED,
        source_work_order_id=uuid4(),
        current_review_run_id=uuid4(),
    )
    updated = wo_repo.update(wo_updated)
    assert updated.name == "修改后名称"
    assert updated.original_requirement == "修改后需求"
    assert updated.user_business_version == "v2.0"
    assert updated.phase is WorkOrderPhase.AI_REVIEW
    assert updated.status is WorkOrderStatus.AI_REVIEW_QUEUED


def test_update_nonexistent_raises(db_session: object) -> None:
    wo_repo = SqlAlchemyWorkOrderRepository(db_session)  # type: ignore[arg-type]
    from reqpilot.domain.errors import NotFoundError

    with pytest.raises(NotFoundError):
        wo_repo.update(
            WorkOrder(
                id=uuid4(),
                project_id=uuid4(),
                name="不存在",
                original_requirement="需求",
            )
        )
