"""Phase 4 P4-B1 领域类型单元测试。

覆盖 ModelRole、ModelMessageRole、ModelMessage、ModelCallContext。
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from reqpilot.domain.modeling import (
    ModelCallContext,
    ModelMessage,
    ModelMessageRole,
    ModelRole,
)

# ================================================================== #
# ModelRole
# ================================================================== #


class TestModelRole:
    def test_values_stable(self) -> None:
        assert ModelRole.FAST == "fast"
        assert ModelRole.STANDARD == "standard"
        assert ModelRole.REASONING == "reasoning"

    def test_is_str_enum(self) -> None:
        assert isinstance(ModelRole.FAST, str)

    def test_three_members(self) -> None:
        members = set(ModelRole)
        assert members == {ModelRole.FAST, ModelRole.STANDARD, ModelRole.REASONING}

    def test_reject_unknown_str(self) -> None:
        with pytest.raises(ValueError):
            ModelRole("unknown")

    def test_reject_non_str(self) -> None:
        with pytest.raises(ValueError):
            ModelRole(123)  # type: ignore[arg-type]


# ================================================================== #
# ModelMessageRole
# ================================================================== #


class TestModelMessageRole:
    def test_values_stable(self) -> None:
        assert ModelMessageRole.SYSTEM == "system"
        assert ModelMessageRole.USER == "user"
        assert ModelMessageRole.ASSISTANT == "assistant"

    def test_is_str_enum(self) -> None:
        assert isinstance(ModelMessageRole.SYSTEM, str)

    def test_three_members(self) -> None:
        members = set(ModelMessageRole)
        expected = {ModelMessageRole.SYSTEM, ModelMessageRole.USER, ModelMessageRole.ASSISTANT}
        assert members == expected

    def test_reject_unknown_str(self) -> None:
        with pytest.raises(ValueError):
            ModelMessageRole("tool")

    def test_reject_non_str(self) -> None:
        with pytest.raises(ValueError):
            ModelMessageRole(None)  # type: ignore[arg-type]


# ================================================================== #
# ModelMessage
# ================================================================== #


class TestModelMessage:
    def test_construct_system(self) -> None:
        msg = ModelMessage(role=ModelMessageRole.SYSTEM, content="Hello")
        assert msg.role == ModelMessageRole.SYSTEM
        assert msg.content == "Hello"

    def test_construct_user(self) -> None:
        msg = ModelMessage(role=ModelMessageRole.USER, content="What is this?")
        assert msg.role == ModelMessageRole.USER
        assert msg.content == "What is this?"

    def test_construct_assistant(self) -> None:
        msg = ModelMessage(role=ModelMessageRole.ASSISTANT, content="It is a test.")
        assert msg.role == ModelMessageRole.ASSISTANT
        assert msg.content == "It is a test."

    def test_strips_content(self) -> None:
        msg = ModelMessage(role=ModelMessageRole.USER, content="  hello  ")
        assert msg.content == "hello"

    def test_blank_content_rejected(self) -> None:
        with pytest.raises(ValueError, match="空白"):
            ModelMessage(role=ModelMessageRole.USER, content="   ")

    def test_empty_content_rejected(self) -> None:
        with pytest.raises(ValueError, match="空白"):
            ModelMessage(role=ModelMessageRole.USER, content="")

    def test_non_str_content_rejected(self) -> None:
        with pytest.raises(ValueError, match="str"):
            ModelMessage(role=ModelMessageRole.USER, content=123)  # type: ignore[arg-type]

    def test_raw_str_not_role(self) -> None:
        with pytest.raises(ValueError, match="ModelMessageRole"):
            ModelMessage(role="system", content="hello")  # type: ignore[arg-type]

    def test_is_frozen(self) -> None:
        msg = ModelMessage(role=ModelMessageRole.USER, content="hello")
        with pytest.raises(FrozenInstanceError):
            msg.role = ModelMessageRole.SYSTEM  # type: ignore[misc]

    def test_hashable(self) -> None:
        a = ModelMessage(role=ModelMessageRole.USER, content="hello")
        b = ModelMessage(role=ModelMessageRole.USER, content="hello")
        assert hash(a) == hash(b)
        assert a == b

    def test_not_equal_different_content(self) -> None:
        a = ModelMessage(role=ModelMessageRole.USER, content="hello")
        b = ModelMessage(role=ModelMessageRole.USER, content="world")
        assert a != b

    def test_no_tool_role(self) -> None:
        """ModelMessageRole 不包含 tool——刻意限制。"""
        assert not hasattr(ModelMessageRole, "TOOL")
        with pytest.raises(ValueError):
            ModelMessageRole("tool")


# ================================================================== #
# ModelCallContext
# ================================================================== #


_TRACE_ID = UUID("11111111-1111-1111-1111-111111111111")
_PROJECT_ID = UUID("22222222-2222-2222-2222-222222222222")


class TestModelCallContext:
    def test_minimal(self) -> None:
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="extraction")
        assert ctx.trace_id == _TRACE_ID
        assert ctx.operation == "extraction"
        assert ctx.prompt_version is None
        assert ctx.project_id is None

    def test_full(self) -> None:
        ctx = ModelCallContext(
            trace_id=_TRACE_ID,
            operation="requirement_extraction",
            prompt_version="v1",
            project_id=_PROJECT_ID,
        )
        assert ctx.trace_id == _TRACE_ID
        assert ctx.operation == "requirement_extraction"
        assert ctx.prompt_version == "v1"
        assert ctx.project_id == _PROJECT_ID

    def test_operation_with_underscores(self) -> None:
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="my_operation_v2")
        assert ctx.operation == "my_operation_v2"

    def test_operation_with_hyphens(self) -> None:
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="my-operation-v2")
        assert ctx.operation == "my-operation-v2"

    def test_operation_single_char(self) -> None:
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="x")
        assert ctx.operation == "x"

    def test_operation_strips(self) -> None:
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="  extract  ")
        assert ctx.operation == "extract"

    def test_operation_blank_rejected(self) -> None:
        with pytest.raises(ValueError, match="空白"):
            ModelCallContext(trace_id=_TRACE_ID, operation="   ")

    def test_operation_empty_rejected(self) -> None:
        with pytest.raises(ValueError, match="空白"):
            ModelCallContext(trace_id=_TRACE_ID, operation="")

    def test_operation_too_long_rejected(self) -> None:
        long_op = "a" * 101
        with pytest.raises(ValueError, match="100"):
            ModelCallContext(trace_id=_TRACE_ID, operation=long_op)

    def test_operation_exactly_100_ok(self) -> None:
        op = "a" * 100
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation=op)
        assert len(ctx.operation) == 100

    def test_operation_uppercase_rejected(self) -> None:
        with pytest.raises(ValueError, match="ASCII"):
            ModelCallContext(trace_id=_TRACE_ID, operation="Extraction")

    def test_operation_leading_underscore_rejected(self) -> None:
        with pytest.raises(ValueError, match="ASCII"):
            ModelCallContext(trace_id=_TRACE_ID, operation="_extraction")

    def test_operation_trailing_hyphen_rejected(self) -> None:
        with pytest.raises(ValueError, match="ASCII"):
            ModelCallContext(trace_id=_TRACE_ID, operation="extraction-")

    def test_operation_special_chars_rejected(self) -> None:
        with pytest.raises(ValueError, match="ASCII"):
            ModelCallContext(trace_id=_TRACE_ID, operation="extract!")

    def test_operation_non_str_rejected(self) -> None:
        with pytest.raises(ValueError):
            ModelCallContext(trace_id=_TRACE_ID, operation=123)  # type: ignore[arg-type]

    def test_trace_id_not_uuid_rejected(self) -> None:
        with pytest.raises(ValueError, match="UUID"):
            ModelCallContext(trace_id="not-uuid", operation="extraction")  # type: ignore[arg-type]

    def test_project_id_not_uuid_rejected(self) -> None:
        with pytest.raises(ValueError, match="UUID"):
            ModelCallContext(
                trace_id=_TRACE_ID,
                operation="extraction",
                project_id="not-uuid",  # type: ignore[arg-type]
            )

    def test_prompt_version_non_str_rejected(self) -> None:
        with pytest.raises(ValueError, match="str"):
            ModelCallContext(
                trace_id=_TRACE_ID,
                operation="extraction",
                prompt_version=123,  # type: ignore[arg-type]
            )

    def test_prompt_version_blank_rejected(self) -> None:
        with pytest.raises(ValueError, match="空白"):
            ModelCallContext(trace_id=_TRACE_ID, operation="extraction", prompt_version="   ")

    def test_prompt_version_too_long_rejected(self) -> None:
        with pytest.raises(ValueError, match="100"):
            ModelCallContext(trace_id=_TRACE_ID, operation="extraction", prompt_version="a" * 101)

    def test_prompt_version_exactly_100_ok(self) -> None:
        pv = "a" * 100
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="extraction", prompt_version=pv)
        assert len(ctx.prompt_version) == 100

    def test_is_frozen(self) -> None:
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="extraction")
        with pytest.raises(FrozenInstanceError):
            ctx.operation = "other"  # type: ignore[misc]

    def test_hashable(self) -> None:
        a = ModelCallContext(trace_id=_TRACE_ID, operation="extraction")
        b = ModelCallContext(trace_id=_TRACE_ID, operation="extraction")
        assert hash(a) == hash(b)
        assert a == b

    def test_uuid_field_generates_stable(self) -> None:
        """确保使用固定 UUID 测试时值不会改变。"""
        ctx = ModelCallContext(trace_id=_TRACE_ID, operation="extraction")
        assert ctx.trace_id == UUID("11111111-1111-1111-1111-111111111111")
