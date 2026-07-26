"""Phase 4 P4-B1 ModelGateway 协议契约测试。

使用 FakeModelGateway 验证协议行为、错误边界和类型安全。
"""

from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import BaseModel, ConfigDict

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelGatewayError,
    ModelProtocolError,
    ModelSchemaValidationError,
    ModelTransientError,
)
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from tests.fakes.model_gateway import FakeModelGateway

# ================================================================== #
# 测试 schema（仅放测试代码）
# ================================================================== #


class ExampleStructuredOutput(BaseModel):
    """最小结构化输出 schema，仅用于测试 FakeModelGateway。"""

    model_config = ConfigDict(extra="forbid")

    summary: str
    confidence: float


class OtherStructuredOutput(BaseModel):
    """不同类型的输出 schema，用于验证类型不匹配检测。"""

    model_config = ConfigDict(extra="forbid")

    title: str
    priority: int


# ================================================================== #
# Helpers
# ================================================================== #

_TRACE_ID = UUID("11111111-1111-1111-1111-111111111111")
_PROJECT_ID = UUID("22222222-2222-2222-2222-222222222222")


def _make_context(**overrides: object) -> ModelCallContext:
    defaults: dict[str, object] = {
        "trace_id": _TRACE_ID,
        "operation": "test_extraction",
    }
    defaults.update(overrides)
    return ModelCallContext(**defaults)  # type: ignore[arg-type]


def _make_messages(*texts: str) -> list[ModelMessage]:
    return [ModelMessage(role=ModelMessageRole.USER, content=t) for t in texts]


# ================================================================== #
# 正常调用
# ================================================================== #


class TestNormalOperations:
    def test_returns_preconfigured_result(self) -> None:
        expected = ExampleStructuredOutput(summary="ok", confidence=0.9)
        fgw = FakeModelGateway(result=expected)
        result = fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=_make_messages("test"),
            output_schema=ExampleStructuredOutput,
            context=_make_context(),
        )
        assert result is expected
        assert result.summary == "ok"
        assert result.confidence == 0.9

    def test_records_single_call(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        messages = _make_messages("hello")
        ctx = _make_context()
        fgw.generate_structured(
            role=ModelRole.FAST,
            messages=messages,
            output_schema=ExampleStructuredOutput,
            context=ctx,
        )
        assert len(fgw.calls) == 1

    def test_records_role(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        fgw.generate_structured(
            role=ModelRole.REASONING,
            messages=_make_messages("test"),
            output_schema=ExampleStructuredOutput,
            context=_make_context(),
        )
        assert fgw.calls[0]["role"] == ModelRole.REASONING

    def test_records_messages(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        msgs = _make_messages("a", "b")
        fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=msgs,
            output_schema=ExampleStructuredOutput,
            context=_make_context(),
        )
        recorded = fgw.calls[0]["messages"]
        assert len(recorded) == 2
        assert recorded[0].content == "a"
        assert recorded[1].content == "b"

    def test_records_output_schema(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=_make_messages("test"),
            output_schema=ExampleStructuredOutput,
            context=_make_context(),
        )
        assert fgw.calls[0]["output_schema"] is ExampleStructuredOutput

    def test_records_context(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        ctx = _make_context(operation="my_op", prompt_version="v2")
        fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=_make_messages("test"),
            output_schema=ExampleStructuredOutput,
            context=ctx,
        )
        recorded_ctx = fgw.calls[0]["context"]
        assert recorded_ctx.operation == "my_op"
        assert recorded_ctx.prompt_version == "v2"

    def test_multiple_calls_ordered(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        for i in range(3):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=_make_messages(str(i)),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )
        assert len(fgw.calls) == 3
        assert fgw.calls[0]["messages"][0].content == "0"
        assert fgw.calls[2]["messages"][0].content == "2"


# ================================================================== #
# 错误传播
# ================================================================== #


class TestErrorPropagation:
    def test_preserves_preconfigured_error(self) -> None:
        fgw = FakeModelGateway(
            result=ExampleStructuredOutput(summary="ok", confidence=0.5),
            error=ModelTransientError("transient"),
        )
        with pytest.raises(ModelTransientError, match="transient"):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=_make_messages("test"),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )

    def test_any_error_type_propagated(self) -> None:
        fgw = FakeModelGateway(
            result=ExampleStructuredOutput(summary="ok", confidence=0.5),
            error=ModelAuthenticationError("auth failed"),
        )
        with pytest.raises(ModelAuthenticationError):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=_make_messages("test"),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )

    def test_error_still_recorded(self) -> None:
        fgw = FakeModelGateway(
            result=ExampleStructuredOutput(summary="ok", confidence=0.5),
            error=ModelProtocolError("protocol"),
        )
        with pytest.raises(ModelProtocolError):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=_make_messages("test"),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )
        assert len(fgw.calls) == 1


# ================================================================== #
# schema 类型不匹配
# ================================================================== #


class TestSchemaTypeMismatch:
    def test_wrong_result_type_raises_ModelSchemaValidationError(self) -> None:
        wrong = OtherStructuredOutput(title="t", priority=1)
        fgw = FakeModelGateway(result=wrong)
        with pytest.raises(ModelSchemaValidationError, match="不匹配"):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=_make_messages("test"),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )

    def test_correct_type_passes(self) -> None:
        correct = ExampleStructuredOutput(summary="s", confidence=1.0)
        fgw = FakeModelGateway(result=correct)
        result = fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=_make_messages("test"),
            output_schema=ExampleStructuredOutput,
            context=_make_context(),
        )
        assert result is correct


# ================================================================== #
# 空 messages
# ================================================================== #


class TestEmptyMessages:
    def test_empty_list_rejected(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        with pytest.raises(ValueError, match="不能为空"):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=[],
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )


# ================================================================== #
# 不可变性
# ================================================================== #


class TestImmutability:
    def test_messages_not_modified(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        msgs = _make_messages("original")
        original_first = msgs[0]
        fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=msgs,
            output_schema=ExampleStructuredOutput,
            context=_make_context(),
        )
        assert msgs[0] is original_first
        assert msgs[0].content == "original"

    def test_context_not_modified(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        ctx = _make_context(operation="my_extraction")
        fgw.generate_structured(
            role=ModelRole.STANDARD,
            messages=_make_messages("test"),
            output_schema=ExampleStructuredOutput,
            context=ctx,
        )
        assert ctx.operation == "my_extraction"


# ================================================================== #
# 未配置 result
# ================================================================== #


class TestUnconfiguredResult:
    def test_raises_runtime_error(self) -> None:
        fgw = FakeModelGateway()
        with pytest.raises(RuntimeError, match="未配置"):
            fgw.generate_structured(
                role=ModelRole.STANDARD,
                messages=_make_messages("test"),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )


# ================================================================== #
# Protocol 静态兼容性
# ================================================================== #


class TestProtocolCompatibility:
    def test_fake_satisfies_protocol(self) -> None:
        fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        assert isinstance(fgw, FakeModelGateway)
        # mypy 会在类型声明时检查 Protocol 兼容性；此处仅验证运行时行为
        assert hasattr(fgw, "generate_structured")

    def test_role_all_values_accepted(self) -> None:
        for role in ModelRole:
            fgw = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
            result = fgw.generate_structured(
                role=role,
                messages=_make_messages("test"),
                output_schema=ExampleStructuredOutput,
                context=_make_context(),
            )
            assert result.summary == "ok"


# ================================================================== #
# 错误继承关系
# ================================================================== #


class TestErrorHierarchy:
    def test_ModelSchemaValidationError_is_ModelGatewayError(self) -> None:
        err = ModelSchemaValidationError("test")
        assert isinstance(err, ModelGatewayError)

    def test_ModelSchemaValidationError_not_ModelProtocolError(self) -> None:
        """ModelSchemaValidationError 与 ModelProtocolError 是不同分支。"""
        err = ModelSchemaValidationError("test")
        assert not isinstance(err, ModelProtocolError)

    def test_ModelSchemaValidationError_not_ModelTransientError(self) -> None:
        err = ModelSchemaValidationError("test")
        assert not isinstance(err, ModelTransientError)
