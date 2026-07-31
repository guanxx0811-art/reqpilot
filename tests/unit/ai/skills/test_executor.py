"""SkillExecutor 单元测试——使用 FakeModelGateway。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.ai.skills.definitions import _BrainstormInput, _BrainstormOutput
from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutor
from reqpilot.ai.skills.registry import create_default_registry
from reqpilot.domain.enums import SkillRunStatus
from reqpilot.domain.errors import ModelGatewayError, SkillNotRegisteredError
from reqpilot.domain.modeling import ModelRole
from tests.fakes.model_gateway import FakeModelGateway


class TestSkillExecutorWithFakeGateway:
    def test_execute_registered_skill_succeeds(self) -> None:
        registry = create_default_registry()
        fake_output = _BrainstormOutput(reply="fake reply", task_id=uuid4())
        gateway = FakeModelGateway(result=fake_output)
        executor = SkillExecutor(registry, gateway)

        request = SkillExecutionRequest(
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            session_id=uuid4(),
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            input_payload=_BrainstormInput(user_message="hello"),
        )

        result = executor.execute(request)
        assert result.status == SkillRunStatus.SUCCEEDED
        assert result.skill_name == "requirement_brainstorm"
        assert result.model_provider == "fake"
        assert result.model_name == "stub"
        assert result.output_payload is not None
        assert isinstance(result.output_payload, _BrainstormOutput)
        assert result.output_payload.reply == "fake reply"

    def test_execute_unregistered_skill_raises(self) -> None:
        registry = create_default_registry()
        gateway = FakeModelGateway(result=_BrainstormOutput(reply="x", task_id=uuid4()))
        executor = SkillExecutor(registry, gateway)

        request = SkillExecutionRequest(
            skill_name="nonexistent_skill",
            skill_version="1.0.0",
            session_id=uuid4(),
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            input_payload=_BrainstormInput(user_message="hello"),
        )

        with pytest.raises(SkillNotRegisteredError):
            executor.execute(request)

    def test_gateway_error_propagates_as_failed(self) -> None:
        registry = create_default_registry()
        gateway = FakeModelGateway(
            result=_BrainstormOutput(reply="x", task_id=uuid4()),
            error=ModelGatewayError("simulated gateway error"),
        )
        executor = SkillExecutor(registry, gateway)

        request = SkillExecutionRequest(
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            session_id=uuid4(),
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            input_payload=_BrainstormInput(user_message="hello"),
        )

        result = executor.execute(request)
        assert result.status == SkillRunStatus.FAILED
        assert result.error is not None
        assert "simulated gateway error" in result.error

    def test_fake_gateway_calls_recorded(self) -> None:
        registry = create_default_registry()
        fake_output = _BrainstormOutput(reply="recorded", task_id=uuid4())
        gateway = FakeModelGateway(result=fake_output)
        executor = SkillExecutor(registry, gateway)

        request = SkillExecutionRequest(
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            session_id=uuid4(),
            request_id=uuid4(),
            generation_intent_id=uuid4(),
            input_payload=_BrainstormInput(user_message="test message"),
        )

        executor.execute(request)
        assert len(gateway.calls) == 1
        assert gateway.calls[0]["role"] == ModelRole.STANDARD

    def test_executor_does_not_import_vendor_sdk(self) -> None:
        """验证 executor 不直接导入 zhipu 或其他模型供应商 SDK。"""
        import inspect

        from reqpilot.ai.skills import executor as exec_module

        source = inspect.getsource(exec_module)
        assert "zhipu" not in source.lower()
        assert "openai" not in source.lower()
