"""ModelGateway contract 测试——typed stub，不依赖 Fake 私有实现。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar
from uuid import uuid4

import pytest
from pydantic import BaseModel, ConfigDict

from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
)
from reqpilot.domain.enums import RequirementType
from reqpilot.domain.errors import ModelSchemaValidationError
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole

_T = TypeVar("_T", bound=BaseModel)


class _SecondaryOutput(BaseModel):
    """第二独立 Pydantic Schema——验证多 Schema 支持。"""

    model_config = ConfigDict(extra="forbid")
    summary: str


class _SequencedGatewayStub:
    """按序列返回 Pydantic 实例的轻量 ModelGateway stub。"""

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
        if not self._results:
            raise RuntimeError("no results left")
        item = self._results.pop(0)
        if not isinstance(item, output_schema):
            raise ModelSchemaValidationError(
                f"expected {output_schema.__name__}, got {type(item).__name__}"
            )
        return item


class TestModelGatewayContracts:
    def test_same_gateway_two_different_schemas(self) -> None:
        """同一个 gateway 依次返回两种不同 Pydantic schema。"""
        r_output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(
                    title="T", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E1"]
                )
            ]
        )
        s_output = _SecondaryOutput(summary="done")

        gateway = _SequencedGatewayStub(r_output, s_output)
        ctx = ModelCallContext(trace_id=uuid4(), operation="requirement_extraction")

        r = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="A")],
            output_schema=RequirementExtractionOutput,
            context=ctx,
        )
        assert isinstance(r, RequirementExtractionOutput)

        s = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="B")],
            output_schema=_SecondaryOutput,
            context=ctx,
        )
        assert isinstance(s, _SecondaryOutput)
        assert s.summary == "done"

    def test_wrong_schema_raises(self) -> None:
        wrong = _SecondaryOutput(summary="x")
        gateway = _SequencedGatewayStub(wrong)
        with pytest.raises(ModelSchemaValidationError):
            gateway.generate_structured(
                role=ModelRole.STANDARD,
                messages=[ModelMessage(role=ModelMessageRole.USER, content="X")],
                output_schema=RequirementExtractionOutput,
                context=ModelCallContext(trace_id=uuid4(), operation="extraction"),
            )

    def test_operation_from_public_api(self) -> None:
        """operation 通过公共 ModelCallContext 构造验证——不访问私有正则。"""
        ctx = ModelCallContext(trace_id=uuid4(), operation="requirement_extraction")
        assert ctx.operation == "requirement_extraction"

        with pytest.raises(ValueError):
            ModelCallContext(trace_id=uuid4(), operation="Invalid-Op!")
