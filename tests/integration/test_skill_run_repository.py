"""SkillRunRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.entity import BrainstormSession, SkillRun
from reqpilot.domain.enums import SkillRunStatus
from reqpilot.domain.errors import RequestIdPayloadConflictError, SkillRunAlreadyActiveError
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.skill_run_repository import (
    SqlAlchemySkillRunRepository,
)


def test_create_and_get(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    run_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))

    run = run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
        )
    )
    assert run.status == SkillRunStatus.QUEUED

    fetched = run_repo.get_by_id(run.id)
    assert fetched is not None
    assert fetched.skill_name == "requirement_brainstorm"


def test_find_active_by_session(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    run_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))

    run = run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            status=SkillRunStatus.RUNNING,
        )
    )

    active = run_repo.find_active_by_session(session.id)
    assert active is not None
    assert active.id == run.id


def test_second_active_run_rejected(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    run_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))

    run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            status=SkillRunStatus.RUNNING,
        )
    )

    with pytest.raises(SkillRunAlreadyActiveError):
        run_repo.create(
            SkillRun(
                session_id=session.id,
                skill_name="user_story_generation",
                skill_version="1.0.0",
                prompt_version="1.0.0",
                request_id=uuid4(),
                generation_intent_id=uuid4(),
                status=SkillRunStatus.QUEUED,
            )
        )


def test_update_status_transition(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    run_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))
    run = run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
        )
    )

    run.status = SkillRunStatus.RUNNING
    updated = run_repo.update(run)
    assert updated.status == SkillRunStatus.RUNNING


def test_request_id_idempotent(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    run_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))
    request_id = uuid4()

    r1 = run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=request_id,
            generation_intent_id=uuid4(),
            payload_fingerprint="fp1",
        )
    )

    # 相同 request_id + 相同 fingerprint → 幂等返回
    r2 = run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=request_id,
            generation_intent_id=uuid4(),
            payload_fingerprint="fp1",
        )
    )
    assert r2.id == r1.id


def test_request_id_conflict_different_fingerprint(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    run_repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))
    request_id = uuid4()

    run_repo.create(
        SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=request_id,
            generation_intent_id=uuid4(),
            payload_fingerprint="fp1",
        )
    )

    with pytest.raises(RequestIdPayloadConflictError):
        run_repo.create(
            SkillRun(
                session_id=session.id,
                skill_name="requirement_brainstorm",
                skill_version="1.0.0",
                prompt_version="1.0.0",
                request_id=request_id,
                generation_intent_id=uuid4(),
                payload_fingerprint="fp2",
            )
        )
