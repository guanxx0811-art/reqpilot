"""BrainstormTurnService 集成测试——真实 PostgreSQL + FakeModelGateway。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

from reqpilot.ai.skills.brainstorm_schemas import (
    ConclusionDeltaItem,
    RequirementBrainstormOutput,
    StructuredDelta,
)
from reqpilot.ai.skills.executor import SkillExecutor
from reqpilot.ai.skills.registry import create_default_registry
from reqpilot.application.services.brainstorm_turn_service import (
    BrainstormTurnService,
)
from reqpilot.application.services.context_service import ContextService
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import (
    BrainstormSessionMode,
    ConclusionCategory,
    ConclusionDeltaAction,
    ConclusionItemStatus,
    StructuredUpdateStatus,
)
from reqpilot.domain.errors import (
    SessionArchivedError,
    SessionNotFoundError,
    TemporarySessionContextForbiddenError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from tests.fakes.model_gateway import FakeModelGateway


def _make_fake_output() -> RequirementBrainstormOutput:
    return RequirementBrainstormOutput(
        assistant_reply="这是一个测试回复，用于验证头脑风暴 turn 编排。",
        follow_up_needed=False,
        structured_delta=StructuredDelta(
            actions=[
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_ROLE,
                    content="测试用户角色",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                    reason="fake extraction",
                ),
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_GOAL,
                    content="测试用户目标",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                    reason="fake extraction",
                ),
            ],
            source_refs=[],
            assumptions=[],
            readiness="partial",
        ),
        readiness="partial",
        assumptions=[],
        warnings=[],
        model_provider="fake",
        model_name="stub",
    )


def _make_service(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> BrainstormTurnService:
    registry = create_default_registry()
    fake_output = _make_fake_output()
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    context_svc = ContextService(uow_factory)
    return BrainstormTurnService(uow_factory, executor, context_svc)


def _make_project_session(uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> BrainstormSession:
    with uow_factory() as uow:
        project = uow.projects.create(Project(name="test-proj"))
        uow.commit()
    return BrainstormSession(
        project_id=project.id,
        mode=BrainstormSessionMode.PROJECT_BOUND,
        title="test",
    )


def test_execute_turn_persists_messages(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    bs = _make_project_session(uow_factory)
    # persist the session first
    with uow_factory() as uow:
        uow.brainstorm_sessions.create(bs)
        uow.commit()

    service = _make_service(uow_factory)
    result = service.execute_turn(
        session_id=bs.id,
        user_content="请分析这个需求",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
    )

    assert result["user_message"] is not None
    assert result["assistant_message"] is not None
    assert result["skill_run"] is not None
    assert result["structured_update_status"] == StructuredUpdateStatus.APPLIED.value
    assert len(result["conclusion_updates"]) == 2


def test_request_id_idempotent(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    bs = _make_project_session(uow_factory)
    with uow_factory() as uow:
        uow.brainstorm_sessions.create(bs)
        uow.commit()

    service = _make_service(uow_factory)
    rid = uuid4()
    result1 = service.execute_turn(
        session_id=bs.id,
        user_content="测试消息",
        request_id=rid,
        generation_intent_id=uuid4(),
    )
    result2 = service.execute_turn(
        session_id=bs.id,
        user_content="测试消息",
        request_id=rid,
        generation_intent_id=uuid4(),
    )
    assert result1["user_message"].id == result2["user_message"].id  # type: ignore[union-attr]


def test_archived_session_rejected(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    bs = BrainstormSession(title="will-archive")
    bs.archive()
    with uow_factory() as uow:
        uow.brainstorm_sessions.create(bs)
        uow.commit()

    service = _make_service(uow_factory)
    with pytest.raises(SessionArchivedError):
        service.execute_turn(
            session_id=bs.id,
            user_content="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
        )


def test_session_not_found(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    service = _make_service(uow_factory)
    with pytest.raises(SessionNotFoundError):
        service.execute_turn(
            session_id=uuid4(),
            user_content="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
        )


def test_temporary_session_context_additions_forbidden(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    bs = BrainstormSession(title="exploratory")
    with uow_factory() as uow:
        uow.brainstorm_sessions.create(bs)
        uow.commit()

    service = _make_service(uow_factory)
    with pytest.raises(TemporarySessionContextForbiddenError):
        service.execute_turn(
            session_id=bs.id,
            user_content="test",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            turn_context_additions=[
                {"resource_type": "project_document", "resource_id": str(uuid4())}
            ],
        )
