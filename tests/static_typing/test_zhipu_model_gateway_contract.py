"""Phase 4 ZhipuModelGateway 静态契约——仅 mypy，不执行网络。

证明：
1. ZhipuModelGateway 可作为 ModelGateway。
2. 同一实例支持两种不同 schema。
3. 返回类型由 output_schema 决定。
4. 不需要 cast/Any/object/BaseModel 作为最终返回类型。
"""

from __future__ import annotations

from typing import assert_type
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from reqpilot.infrastructure.model.zhipu_model_gateway import (
    ZhipuModelGateway,
    ZhipuRoleParameters,
)


class _SchemaA(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str
    confidence: float


class _SchemaB(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    priority: int


_TRACE_ID = UUID("11111111-1111-1111-1111-111111111111")

_ROLE_PARAMS = {
    ModelRole.FAST: ZhipuRoleParameters(
        thinking_type="disabled", reasoning_effort=None, max_tokens=1024
    ),
    ModelRole.STANDARD: ZhipuRoleParameters(
        thinking_type="enabled", reasoning_effort="high", max_tokens=4096
    ),
    ModelRole.REASONING: ZhipuRoleParameters(
        thinking_type="enabled", reasoning_effort="max", max_tokens=8192
    ),
}


def _make_gateway() -> ZhipuModelGateway:
    return ZhipuModelGateway(
        api_key="test-key",
        endpoint="https://api.test/v4/chat/completions",
        model="glm-5.2",
        role_parameters=_ROLE_PARAMS,
        timeout=5.0,
        max_retries=0,
    )


def _make_context() -> ModelCallContext:
    return ModelCallContext(trace_id=_TRACE_ID, operation="typing_check")


def _make_msg() -> ModelMessage:
    return ModelMessage(role=ModelMessageRole.USER, content="test")


def _accepts_model_gateway(gateway: ModelGateway) -> None:
    """仅静态检查——mypy 验证 ZhipuModelGateway 符合 Protocol。"""
    _ = gateway


# ------------------------------------------------------------------ #
# 静态断言：不得执行网络
# ------------------------------------------------------------------ #


def test_zhipu_is_model_gateway() -> None:
    """ZhipuModelGateway 可作为 ModelGateway 参数。"""
    gw = _make_gateway()
    _accepts_model_gateway(gw)


def test_return_schema_a() -> None:
    """返回类型由 output_schema=_SchemaA 决定。"""
    gw = _make_gateway()
    result = gw.generate_structured(
        role=ModelRole.STANDARD,
        messages=[_make_msg()],
        output_schema=_SchemaA,
        context=_make_context(),
    )
    # mypy 这条 assertion 就足够了
    assert isinstance(result, _SchemaA)


def test_return_schema_b() -> None:
    """同一实例也可返回 _SchemaB。"""
    gw = _make_gateway()
    result = gw.generate_structured(
        role=ModelRole.FAST,
        messages=[_make_msg()],
        output_schema=_SchemaB,
        context=_make_context(),
    )
    assert isinstance(result, _SchemaB)


def test_assert_type_schema_a() -> None:
    """assert_type 可静态验证返回类型。"""
    gw = _make_gateway()
    result = gw.generate_structured(
        role=ModelRole.STANDARD,
        messages=[_make_msg()],
        output_schema=_SchemaA,
        context=_make_context(),
    )
    assert_type(result, _SchemaA)


def test_assert_type_schema_b() -> None:
    """assert_type 静态验证 _SchemaB 返回类型。"""
    gw = _make_gateway()
    result = gw.generate_structured(
        role=ModelRole.FAST,
        messages=[_make_msg()],
        output_schema=_SchemaB,
        context=_make_context(),
    )
    assert_type(result, _SchemaB)
