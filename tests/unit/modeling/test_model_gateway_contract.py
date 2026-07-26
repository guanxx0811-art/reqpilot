"""Phase 4 P4-B1 ModelGateway 协议契约测试。

使用 FakeModelGateway 验证协议行为、错误边界和类型安全。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast
from uuid import UUID

import pytest
from pydantic import BaseModel, ConfigDict

from reqpilot.application.ports.model_gateway import ModelGateway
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
        recorded = cast("Sequence[ModelMessage]", fgw.calls[0]["messages"])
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
        recorded_ctx = cast(ModelCallContext, fgw.calls[0]["context"])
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
        msgs0 = cast("Sequence[ModelMessage]", fgw.calls[0]["messages"])
        msgs2 = cast("Sequence[ModelMessage]", fgw.calls[2]["messages"])
        assert msgs0[0].content == "0"
        assert msgs2[0].content == "2"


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
# 静态 Protocol 兼容性——由 mypy 验证，非 hasattr 伪测试
# ================================================================== #

# 全局函数：接受 ModelGateway，mypy 检查 FakeModelGateway 可否传入。


def _accepts_model_gateway(gateway: ModelGateway) -> None:
    """仅用于静态类型检查——mypy 验证 FakeModelGateway 符合 Protocol。"""
    _ = gateway  # 不执行任何运行时逻辑


def _invoke_example(gateway: ModelGateway) -> ExampleStructuredOutput:
    """同一 gateway 返回 ExampleStructuredOutput——返回类型由 output_schema 决定。"""
    return gateway.generate_structured(
        role=ModelRole.STANDARD,
        messages=[ModelMessage(role=ModelMessageRole.USER, content="test")],
        output_schema=ExampleStructuredOutput,
        context=ModelCallContext(
            trace_id=_TRACE_ID,
            operation="static_check",
        ),
    )


def _invoke_other(gateway: ModelGateway) -> OtherStructuredOutput:
    """同一 gateway 返回 OtherStructuredOutput——证明不绑定单一 schema。"""
    return gateway.generate_structured(
        role=ModelRole.FAST,
        messages=[ModelMessage(role=ModelMessageRole.USER, content="priority check")],
        output_schema=OtherStructuredOutput,
        context=ModelCallContext(
            trace_id=_TRACE_ID,
            operation="static_check",
        ),
    )


class TestProtocolCompatibility:
    def test_fake_passed_to_accepts_function(self) -> None:
        """FakeModelGateway 可作为 ModelGateway 参数传入——mypy 验证结构兼容。"""
        fake = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        _accepts_model_gateway(fake)
        # 无异常 = mypy 不报 incompatible type

    def test_return_type_inferred_from_schema_example(self) -> None:
        """返回值静态类型由 output_schema 决定：ExampleStructuredOutput。"""
        fake = FakeModelGateway(result=ExampleStructuredOutput(summary="ok", confidence=0.5))
        result: ExampleStructuredOutput = _invoke_example(fake)
        assert result.summary == "ok"
        assert result.confidence == 0.5

    def test_return_type_inferred_from_schema_other(self) -> None:
        """同一 fake 实例返回 OtherStructuredOutput——证明多 schema 支持。"""
        fake = FakeModelGateway(result=OtherStructuredOutput(title="urgent", priority=1))
        result: OtherStructuredOutput = _invoke_other(fake)
        assert result.title == "urgent"
        assert result.priority == 1

    def test_same_gateway_two_schemas(self) -> None:
        """同一 gateway 实例先后处理两种不同 schema，返回类型各自正确。"""
        fake = FakeModelGateway()
        # 需要每次调用前换 result，因为 fake 只存单值
        fake._result = ExampleStructuredOutput(summary="first", confidence=0.9)
        r1: ExampleStructuredOutput = _invoke_example(fake)
        assert r1.summary == "first"

        fake._result = OtherStructuredOutput(title="second", priority=2)
        r2: OtherStructuredOutput = _invoke_other(fake)
        assert r2.title == "second"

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
