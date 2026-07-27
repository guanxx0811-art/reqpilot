"""ModelGateway contract 测试——同一 gateway 处理多种 output schema。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import BaseModel

from reqpilot.application.ai.schemas import (
    RequirementExtractionOutput,
    ReviewIssueAnalysisOutput,
)
from reqpilot.domain.errors import ModelSchemaValidationError
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from tests.fakes.model_gateway import FakeModelGateway


class _OtherOutput(BaseModel):
    value: str


class TestModelGatewayContracts:
    def test_requirement_extraction_output(self) -> None:
        from reqpilot.application.ai.schemas import RequirementCandidateSchema

        expected = RequirementExtractionOutput(
            candidates=[RequirementCandidateSchema(title="T", requirement_type="functional")]
        )
        gateway = FakeModelGateway(result=expected)
        ctx = ModelCallContext(
            trace_id=uuid4(),
            operation="requirement_extraction",
        )
        result = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="提取需求")],
            output_schema=RequirementExtractionOutput,
            context=ctx,
        )
        assert isinstance(result, RequirementExtractionOutput)
        assert len(result.candidates) == 1

    def test_issue_analysis_output(self) -> None:
        from reqpilot.application.ai.schemas import ReviewIssueItem

        expected = ReviewIssueAnalysisOutput(
            issues=[ReviewIssueItem(issue_type="conflict", description="desc", severity="high")]
        )
        gateway = FakeModelGateway(result=expected)
        ctx = ModelCallContext(
            trace_id=uuid4(),
            operation="detect_issues",
        )
        result = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="检测问题")],
            output_schema=ReviewIssueAnalysisOutput,
            context=ctx,
        )
        assert isinstance(result, ReviewIssueAnalysisOutput)
        assert len(result.issues) == 1

    def test_same_gateway_two_schemas(self) -> None:
        """同一个 gateway 处理两种不同 schema。"""
        from reqpilot.application.ai.schemas import RequirementCandidateSchema, ReviewIssueItem

        r_output = RequirementExtractionOutput(
            candidates=[RequirementCandidateSchema(title="T", requirement_type="functional")]
        )
        i_output = ReviewIssueAnalysisOutput(
            issues=[ReviewIssueItem(issue_type="conflict", description="desc", severity="high")]
        )

        gateway = FakeModelGateway()  # 不预设 result
        ctx = ModelCallContext(
            trace_id=uuid4(),
            operation="extraction",
        )

        # Schema A
        gateway._result = r_output
        r = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="A")],
            output_schema=RequirementExtractionOutput,
            context=ctx,
        )
        assert isinstance(r, RequirementExtractionOutput)

        # Schema B
        gateway._result = i_output
        i = gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="B")],
            output_schema=ReviewIssueAnalysisOutput,
            context=ctx,
        )
        assert isinstance(i, ReviewIssueAnalysisOutput)

    def test_wrong_schema_raises(self) -> None:
        gateway = FakeModelGateway(result=_OtherOutput(value="x"))
        ctx = ModelCallContext(
            trace_id=uuid4(),
            operation="extraction",
        )
        with pytest.raises(ModelSchemaValidationError):
            gateway.generate_structured(
                role=ModelRole.STANDARD,
                messages=[ModelMessage(role=ModelMessageRole.USER, content="X")],
                output_schema=RequirementExtractionOutput,
                context=ctx,
            )

    def test_operation_is_stable_machine_code(self) -> None:
        gateway = FakeModelGateway(result=RequirementExtractionOutput(candidates=[]))
        ctx = ModelCallContext(
            trace_id=uuid4(),
            operation="requirement_extraction",
        )
        gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=[ModelMessage(role=ModelMessageRole.USER, content="X")],
            output_schema=RequirementExtractionOutput,
            context=ctx,
        )
        assert gateway.calls[0]["context"].operation == "requirement_extraction"
