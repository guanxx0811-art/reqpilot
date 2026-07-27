"""P5-B2 _SequencedGatewayStub 静态契约——仅 mypy，不执行。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar, assert_type
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole

_T = TypeVar("_T", bound=BaseModel)


class _SchemaA(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str


class _SchemaB(BaseModel):
    model_config = ConfigDict(extra="forbid")
    count: int


class _SequencedGatewayStub:
    """仅用于静态类型检查——不运行。"""

    def __init__(self, *results: BaseModel) -> None:
        self._results = list(results)

    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: Sequence[ModelMessage],
        output_schema: type[_T],
        context: ModelCallContext,
    ) -> _T:
        item = self._results.pop(0)
        if not isinstance(item, output_schema):
            raise TypeError("type mismatch")
        return item


def _accepts_model_gateway(gateway: ModelGateway) -> None:
    """gateway 可作为 ModelGateway 参数传入。"""
    pass


def _test_stub_is_model_gateway() -> None:
    stub = _SequencedGatewayStub(_SchemaA(value="x"), _SchemaB(count=1))
    # stub 可作为 ModelGateway
    _accepts_model_gateway(stub)


def _test_two_schemas() -> None:
    ctx = ModelCallContext(
        trace_id=UUID("00000000-0000-0000-0000-000000000001"),
        operation="test_op",
    )
    msg = [ModelMessage(role=ModelMessageRole.USER, content="x")]
    stub = _SequencedGatewayStub(_SchemaA(value="x"), _SchemaB(count=1))

    r1 = stub.generate_structured(
        role=ModelRole.STANDARD,
        messages=msg,
        output_schema=_SchemaA,
        context=ctx,
    )
    assert_type(r1, _SchemaA)  # type: ignore[unused-ignore]

    r2 = stub.generate_structured(
        role=ModelRole.STANDARD,
        messages=msg,
        output_schema=_SchemaB,
        context=ctx,
    )
    assert_type(r2, _SchemaB)  # type: ignore[unused-ignore]
