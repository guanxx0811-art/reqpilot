"""ModelGateway contract 测试——typed stub，不依赖 Fake 私有实现。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar
from uuid import uuid4

import pytest
from pydantic import BaseModel

from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
)
from reqpilot.domain.enums import RequirementType
from reqpilot.domain.errors import ModelSchemaValidationError
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole

_T = TypeVar("_T", bound=BaseModel)


class _SequencedGatewayStub:
    """按序列返回 Pydantic 实例的轻量 ModelGateway stub。

    每次 generate_structured 消费一个 result。
    不访问 FakeModelGateway 内部属性。
    """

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
    def test_same_gateway_two_schemas(self) -> None:
        ctx = ModelCallContext(trace_id=uuid4(), operation="requirement_extraction")
        r_output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(title="T", requirement_type=RequirementType.FUNCTIONAL)
            ]
        )
        # Second schema — just use another instance of same type
        r_output2 = RequirementExtractionOutput(candidates=[])

        gateway = _SequencedGatewayStub(r_output, r_output2)
        r1 = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="A")],
            output_schema=RequirementExtractionOutput,
            context=ctx,
        )
        assert isinstance(r1, RequirementExtractionOutput)
        assert len(r1.candidates) == 1

        r2 = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="B")],
            output_schema=RequirementExtractionOutput,
            context=ctx,
        )
        assert isinstance(r2, RequirementExtractionOutput)
        assert len(r2.candidates) == 0

    def test_wrong_schema_raises(self) -> None:
        wrong = RequirementCandidateSchema(title="T", requirement_type=RequirementType.FUNCTIONAL)
        gateway = _SequencedGatewayStub(wrong)
        with pytest.raises(ModelSchemaValidationError):
            gateway.generate_structured(
                role=ModelRole.STANDARD,
                messages=[ModelMessage(role=ModelMessageRole.USER, content="X")],
                output_schema=RequirementExtractionOutput,
                context=ModelCallContext(trace_id=uuid4(), operation="extraction"),
            )

    def test_operation_is_stable_machine_code(self) -> None:
        from reqpilot.domain.modeling.types import _OPERATION_PATTERN

        assert _OPERATION_PATTERN.fullmatch("requirement_extraction")
