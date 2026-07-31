"""ContextService 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.domain.brainstorm.context_entity import SessionContextSelection
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import (
    BrainstormSessionMode,
    ContextResourceType,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.repositories.session_context_selection_repository import (
    SqlAlchemySessionContextSelectionRepository,
)


def test_temporary_session_has_no_project_id(db_session: object) -> None:
    """临时会话 project_id=None，service 层据此阻断上下文。"""
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = repo.create(BrainstormSession(title="exploratory"))
    assert bs.project_id is None


def test_project_session_can_have_context(db_session: object) -> None:
    """项目会话可以添加和列出上下文。"""
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test-proj"))
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(
        BrainstormSession(
            project_id=project.id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
            title="test",
        )
    )
    ctx_repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    sel = ctx_repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=project.id,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=uuid4(),
        )
    )
    assert sel.status.value == "active"

    active = ctx_repo.list_active(bs.id)
    assert len(active) == 1

    # remove
    ctx_repo.remove(sel.id)
    assert ctx_repo.list_active(bs.id) == []


def test_duplicate_add_is_idempotent(db_session: object) -> None:
    """重复添加同资源幂等返回已有。"""
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test-proj"))
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(
        BrainstormSession(
            project_id=project.id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
            title="test",
        )
    )
    ctx_repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    rid = uuid4()
    sel1 = ctx_repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=project.id,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    sel2 = ctx_repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=project.id,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    assert sel1.id == sel2.id


def test_remove_and_reactivate(db_session: object) -> None:
    """移除后重新添加→ reactivate。"""
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test-proj"))
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(
        BrainstormSession(
            project_id=project.id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
            title="test",
        )
    )
    ctx_repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    rid = uuid4()
    sel = ctx_repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=project.id,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    ctx_repo.remove(sel.id)

    reactivated = ctx_repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=project.id,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    assert reactivated.status.value == "active"
    assert reactivated.removed_at is None


def test_temporary_session_no_context_in_db(db_session: object) -> None:
    """临时会话不绑定项目→数据库层面无 project_id，list_active 返回空。"""
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="exploratory"))
    ctx_repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]
    active = ctx_repo.list_active(bs.id)
    assert len(active) == 0
