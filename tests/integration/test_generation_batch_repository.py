"""GenerationBatchRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.entity import BrainstormSession, SkillRun
from reqpilot.domain.brainstorm.story_entity import GenerationBatch
from reqpilot.domain.enums import GenerationKind
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.generation_batch_repository import (
    SqlAlchemyGenerationBatchRepository,
)
from reqpilot.infrastructure.database.repositories.skill_run_repository import (
    SqlAlchemySkillRunRepository,
)


def _create_session(db_session: object) -> BrainstormSession:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    return repo.create(BrainstormSession(title="test"))


def _create_skill_run(db_session: object, session_id: object) -> SkillRun:
    repo = SqlAlchemySkillRunRepository(db_session)  # type: ignore[arg-type]
    from reqpilot.domain.enums import SkillRunStatus

    run = SkillRun(
        session_id=session_id,  # type: ignore[arg-type]
        skill_name="test_skill",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        status=SkillRunStatus.SUCCEEDED,
    )
    return repo.create(run)


def test_create_batch(db_session: object) -> None:
    repo = SqlAlchemyGenerationBatchRepository(db_session)  # type: ignore[arg-type]
    bs = _create_session(db_session)
    sr = _create_skill_run(db_session, bs.id)
    batch = GenerationBatch(
        session_id=bs.id,
        skill_run_id=sr.id,
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        batch_number=1,
        generation_kind=GenerationKind.INITIAL,
        story_count=3,
    )
    created = repo.create(batch)
    assert created.id == batch.id
    assert created.batch_number == 1
    assert created.generation_kind == GenerationKind.INITIAL


def test_list_by_session(db_session: object) -> None:
    repo = SqlAlchemyGenerationBatchRepository(db_session)  # type: ignore[arg-type]
    bs = _create_session(db_session)
    sr = _create_skill_run(db_session, bs.id)
    repo.create(
        GenerationBatch(
            session_id=bs.id,
            skill_run_id=sr.id,
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            batch_number=1,
            generation_kind=GenerationKind.INITIAL,
            story_count=2,
        )
    )
    sr2 = _create_skill_run(db_session, bs.id)
    repo.create(
        GenerationBatch(
            session_id=bs.id,
            skill_run_id=sr2.id,
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            batch_number=2,
            generation_kind=GenerationKind.REGENERATE_ALL,
            story_count=1,
        )
    )
    results = repo.list_by_session(bs.id)
    assert len(results) == 2
    assert results[0].batch_number == 2  # DESC order


def test_find_by_request_id(db_session: object) -> None:
    repo = SqlAlchemyGenerationBatchRepository(db_session)  # type: ignore[arg-type]
    bs = _create_session(db_session)
    sr = _create_skill_run(db_session, bs.id)
    rid = uuid4()
    repo.create(
        GenerationBatch(
            session_id=bs.id,
            skill_run_id=sr.id,
            request_id=rid,
            generation_intent_id=uuid4(),
            batch_number=1,
            generation_kind=GenerationKind.INITIAL,
            story_count=1,
        )
    )
    found = repo.find_by_request_id(bs.id, rid)
    assert found is not None
    assert found.request_id == rid
    not_found = repo.find_by_request_id(bs.id, uuid4())
    assert not_found is None


def test_get_next_batch_number(db_session: object) -> None:
    repo = SqlAlchemyGenerationBatchRepository(db_session)  # type: ignore[arg-type]
    bs = _create_session(db_session)
    assert repo.get_next_batch_number(bs.id) == 1
    sr = _create_skill_run(db_session, bs.id)
    repo.create(
        GenerationBatch(
            session_id=bs.id,
            skill_run_id=sr.id,
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            batch_number=1,
            generation_kind=GenerationKind.INITIAL,
            story_count=1,
        )
    )
    assert repo.get_next_batch_number(bs.id) == 2
