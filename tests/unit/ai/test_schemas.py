"""Pydantic output schema 测试。"""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
)
from reqpilot.domain.enums import RequirementType, RiskLevel


class TestRequirementCandidateSchema:
    def test_minimal_valid(self) -> None:
        c = RequirementCandidateSchema(
            title="用户登录", requirement_type=RequirementType.FUNCTIONAL
        )
        assert c.title == "用户登录"
        assert c.risk_level is RiskLevel.MEDIUM

    def test_enum_requirement_type(self) -> None:
        c = RequirementCandidateSchema(title="T", requirement_type=RequirementType.DATA)
        assert c.requirement_type is RequirementType.DATA

    def test_enum_risk_level(self) -> None:
        c = RequirementCandidateSchema(
            title="T", requirement_type=RequirementType.FUNCTIONAL, risk_level=RiskLevel.CRITICAL
        )
        assert c.risk_level is RiskLevel.CRITICAL

    def test_invalid_enum_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="T", requirement_type="invalid_enum")  # type: ignore[arg-type]

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                project_id="xxx",  # type: ignore[call-arg]
            )

    def test_blank_title_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="   ", requirement_type=RequirementType.FUNCTIONAL)

    def test_title_max_200(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(title="a" * 201, requirement_type=RequirementType.FUNCTIONAL)

    def test_optional_description_blank_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, description="   "
            )

    def test_optional_user_role_blank_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, user_role="   "
            )

    def test_confidence_bool_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                confidence=True,  # type: ignore[arg-type]
            )

    def test_confidence_nan_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, confidence=math.nan
            )

    def test_confidence_inf_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, confidence=float("inf")
            )

    def test_confidence_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, confidence=1.5
            )
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, confidence=-0.1
            )

    def test_invalid_citation_format(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E0"]
            )

    def test_duplicate_citation(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, citation_ids=["E1", "E1"]
            )

    def test_duplicate_business_rules(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, business_rules=["A", "A"]
            )

    def test_list_item_max_length(self) -> None:
        with pytest.raises(ValidationError):
            RequirementCandidateSchema(
                title="T", requirement_type=RequirementType.FUNCTIONAL, business_rules=["a" * 1001]
            )

    def test_full_valid(self) -> None:
        c = RequirementCandidateSchema(
            title="用户登录",
            requirement_type=RequirementType.FUNCTIONAL,
            description="支持邮箱登录",
            user_role="普通用户",
            scenario="打开页面",
            expected_behavior="成功登录",
            business_rules=["密码至少8位"],
            acceptance_criteria=["正确凭据可登录"],
            risk_level=RiskLevel.HIGH,
            confidence=0.95,
            citation_ids=["E1", "E2"],
        )
        assert c.citation_ids == ["E1", "E2"]


class TestRequirementExtractionOutput:
    def test_sufficient_with_candidates(self) -> None:
        output = RequirementExtractionOutput(
            candidates=[
                RequirementCandidateSchema(title="T", requirement_type=RequirementType.FUNCTIONAL)
            ],
            evidence_sufficient=True,
        )
        assert len(output.candidates) == 1
        assert output.evidence_sufficient is True

    def test_sufficient_empty_candidates(self) -> None:
        output = RequirementExtractionOutput(candidates=[], evidence_sufficient=True)
        assert output.candidates == []

    def test_insufficient_no_candidates(self) -> None:
        output = RequirementExtractionOutput(
            candidates=[], evidence_sufficient=False, insufficient_evidence_reason="原文模糊"
        )
        assert output.candidates == []
        assert output.evidence_sufficient is False

    def test_insufficient_with_candidates_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementExtractionOutput(
                candidates=[
                    RequirementCandidateSchema(
                        title="T", requirement_type=RequirementType.FUNCTIONAL
                    )
                ],
                evidence_sufficient=False,
                insufficient_evidence_reason="原文模糊",
            )

    def test_insufficient_without_reason_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementExtractionOutput(candidates=[], evidence_sufficient=False)

    def test_sufficient_with_reason_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementExtractionOutput(
                candidates=[],
                evidence_sufficient=True,
                insufficient_evidence_reason="should not be here",
            )

    def test_bool_coercion_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RequirementExtractionOutput(candidates=[], evidence_sufficient="true")  # type: ignore[arg-type]

    def test_candidates_max_50(self) -> None:
        candidates = [
            RequirementCandidateSchema(title=f"T{i}", requirement_type=RequirementType.FUNCTIONAL)
            for i in range(50)
        ]
        output = RequirementExtractionOutput(candidates=candidates)
        assert len(output.candidates) == 50

    def test_candidates_exceeds_50(self) -> None:
        with pytest.raises(ValidationError):
            RequirementExtractionOutput(
                candidates=[
                    RequirementCandidateSchema(
                        title=f"T{i}", requirement_type=RequirementType.FUNCTIONAL
                    )
                    for i in range(51)
                ]
            )
