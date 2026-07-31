"""SessionContextSelectionRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import UUID, uuid4

from reqpilot.domain.brainstorm.context_entity import SessionContextSelection
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import ContextResourceType, ContextSelectionStatus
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


def _setup(db_session: object) -> tuple[UUID, BrainstormSession]:
    """创建测试用的 project 和 session，返回 (project_id, session)。"""
    proj_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    project = proj_repo.create(Project(name="test-proj"))
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    bs = session_repo.create(BrainstormSession(title="test", project_id=None))
    return project.id, bs


def test_create_active_selection(db_session: object) -> None:
    pid, bs = _setup(db_session)
    repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    sel = SessionContextSelection(
        session_id=bs.id,
        project_id=pid,
        resource_type=ContextResourceType.PROJECT_DOCUMENT,
        resource_id=uuid4(),
        display_label="test doc",
    )
    created = repo.create(sel)
    assert created.status == ContextSelectionStatus.ACTIVE
    assert created.display_label == "test doc"


def test_duplicate_add_is_idempotent(db_session: object) -> None:
    pid, bs = _setup(db_session)
    repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    rid = uuid4()
    sel1 = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    sel2 = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    assert sel1.id == sel2.id


def test_removed_resource_reactivates(db_session: object) -> None:
    pid, bs = _setup(db_session)
    repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    rid = uuid4()
    sel = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    repo.remove(sel.id)

    reactivated = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
            display_label="updated label",
        )
    )
    assert reactivated.status == ContextSelectionStatus.ACTIVE
    assert reactivated.removed_at is None
    assert reactivated.display_label == "updated label"


def test_remove_selection(db_session: object) -> None:
    pid, bs = _setup(db_session)
    repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    sel = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=uuid4(),
        )
    )
    removed = repo.remove(sel.id)
    assert removed.status == ContextSelectionStatus.REMOVED
    assert removed.removed_at is not None


def test_list_active_only(db_session: object) -> None:
    pid, bs = _setup(db_session)
    repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    sel1 = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=uuid4(),
        )
    )
    sel2 = repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.REQUIREMENT_VERSION,
            resource_id=uuid4(),
        )
    )
    repo.remove(sel1.id)
    active = repo.list_active(bs.id)
    assert len(active) == 1
    assert active[0].id == sel2.id


def test_find_active(db_session: object) -> None:
    pid, bs = _setup(db_session)
    repo = SqlAlchemySessionContextSelectionRepository(db_session)  # type: ignore[arg-type]

    rid = uuid4()
    repo.create(
        SessionContextSelection(
            session_id=bs.id,
            project_id=pid,
            resource_type=ContextResourceType.PROJECT_DOCUMENT,
            resource_id=rid,
        )
    )
    found = repo.find_active(bs.id, ContextResourceType.PROJECT_DOCUMENT.value, rid)
    assert found is not None
