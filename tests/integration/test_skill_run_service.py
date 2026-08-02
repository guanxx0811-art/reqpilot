"""SkillRunService 集成测试——真实 PostgreSQL + FakeModelGateway。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

from reqpilot.ai.skills.brainstorm_schemas import (
    RequirementBrainstormInput,
    RequirementBrainstormOutput,
    StructuredDelta,
)
from reqpilot.ai.skills.executor import SkillExecutor
from reqpilot.ai.skills.registry import create_default_registry
from reqpilot.application.services.brainstorm_session_service import (
    BrainstormSessionService,
)
from reqpilot.application.services.skill_run_service import SkillRunService
from reqpilot.domain.enums import SkillRunStatus
from reqpilot.domain.errors import (
    RequestIdPayloadConflictError,
    SessionNotFoundError,
    SkillRunAlreadyActiveError,
    SkillRunNotCancellableError,
    SkillRunNotFoundError,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from tests.fakes.model_gateway import FakeModelGateway


def _make_input(user_message: str = "hello") -> RequirementBrainstormInput:
    return RequirementBrainstormInput(
        session_id=uuid4(),
        session_mode="exploratory",
        current_user_message=user_message,
        skill_version="1.0.0",
        prompt_version="1.0.0",
        generation_intent_id=uuid4(),
    )


def _make_service(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> SkillRunService:
    registry = create_default_registry()
    fake_output = RequirementBrainstormOutput(
        assistant_reply="ok",
        structured_delta=StructuredDelta(actions=[], source_refs=[], assumptions=[]),
    )
    gateway = FakeModelGateway(result=fake_output)
    executor = SkillExecutor(registry, gateway)
    return SkillRunService(uow_factory, executor)


def test_start_fake_run_succeeds(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    session = session_svc.create_session(title="test")

    service = _make_service(uow_factory)
    run = service.start_run(
        session_id=session.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        input_payload=_make_input(),
    )
    assert run.status == SkillRunStatus.SUCCEEDED
    assert run.model_provider == "fake"
    assert run.model_name == "fake-test-model"
    assert run.model_params_snapshot == {"provider": "fake", "model": "fake-test-model"}


def test_request_id_idempotent(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    session = session_svc.create_session(title="test")

    service = _make_service(uow_factory)
    request_id = uuid4()
    payload = _make_input()

    r1 = service.start_run(
        session_id=session.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=request_id,
        generation_intent_id=uuid4(),
        input_payload=payload,
    )
    r2 = service.start_run(
        session_id=session.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=request_id,
        generation_intent_id=uuid4(),
        input_payload=payload,
    )
    assert r2.id == r1.id


def test_request_id_conflict_different_payload(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    session = session_svc.create_session(title="test")

    service = _make_service(uow_factory)
    request_id = uuid4()

    service.start_run(
        session_id=session.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=request_id,
        generation_intent_id=uuid4(),
        input_payload=_make_input(),
    )
    with pytest.raises(RequestIdPayloadConflictError):
        service.start_run(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=request_id,
            generation_intent_id=uuid4(),
            input_payload=_make_input(user_message="different"),
        )


def test_second_active_run_rejected(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    session = session_svc.create_session(title="test")

    service = _make_service(uow_factory)

    # 第一个 run（完整执行完成）
    service.start_run(
        session_id=session.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        input_payload=_make_input(),
    )

    # 直接插入第二个 active run 到数据库来测试互斥（绕开 service 幂等检查）
    with uow_factory() as uow:
        from reqpilot.domain.brainstorm.entity import SkillRun

        run = SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            status=SkillRunStatus.RUNNING,
        )
        uow.skill_runs.create(run)
        uow.commit()

    # 第三个请求应被单会话互斥阻断
    with pytest.raises(SkillRunAlreadyActiveError):
        service.start_run(
            session_id=session.id,
            skill_name="user_story_generation",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            input_payload=_make_input(user_message="test"),
        )


def test_cancel_run(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    session = session_svc.create_session(title="test")

    service = _make_service(uow_factory)

    # 先创建 QUEUED 状态的 run（直接通过 repo 创建，不执行）
    with uow_factory() as uow:
        from reqpilot.domain.brainstorm.entity import SkillRun

        run = SkillRun(
            session_id=session.id,
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            status=SkillRunStatus.QUEUED,
        )
        created = uow.skill_runs.create(run)
        uow.commit()

    cancelled = service.cancel_run(created.id)
    assert cancelled.status == SkillRunStatus.CANCELLED


def test_cannot_cancel_succeeded_run(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    session = session_svc.create_session(title="test")

    service = _make_service(uow_factory)
    run = service.start_run(
        session_id=session.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        input_payload=_make_input(),
    )
    assert run.status == SkillRunStatus.SUCCEEDED

    with pytest.raises(SkillRunNotCancellableError):
        service.cancel_run(run.id)


def test_different_sessions_independent(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    session_svc = BrainstormSessionService(uow_factory)
    s1 = session_svc.create_session(title="s1")
    s2 = session_svc.create_session(title="s2")

    service = _make_service(uow_factory)

    r1 = service.start_run(
        session_id=s1.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        input_payload=_make_input(),
    )
    r2 = service.start_run(
        session_id=s2.id,
        skill_name="requirement_brainstorm",
        skill_version="1.0.0",
        prompt_version="1.0.0",
        request_id=uuid4(),
        generation_intent_id=uuid4(),
        input_payload=_make_input(user_message="world"),
    )
    assert r1.session_id != r2.session_id
    assert r1.status == SkillRunStatus.SUCCEEDED
    assert r2.status == SkillRunStatus.SUCCEEDED


def test_session_not_found(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    service = _make_service(uow_factory)
    with pytest.raises(SessionNotFoundError):
        service.start_run(
            session_id=uuid4(),
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            prompt_version="1.0.0",
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            input_payload=_make_input(),
        )


def test_get_run_not_found(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    service = _make_service(uow_factory)
    with pytest.raises(SkillRunNotFoundError):
        service.get_run(uuid4())
