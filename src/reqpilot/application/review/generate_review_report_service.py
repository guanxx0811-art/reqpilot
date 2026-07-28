"""GenerateReviewReportService——基于已检测 Issue 调用 LLM 生成结构化报告。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ai.issue_catalog import IssueCandidateCatalog
from reqpilot.application.ai.schemas import ReviewReportOutput
from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.application.review.report_catalog import ValidatedReport, validate_report_output
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole

_PROMPT_VERSION = "report_generation_v1"


class GenerateReviewReportService:
    def __init__(self, model_gateway: ModelGateway) -> None:
        self._gateway = model_gateway

    def execute(
        self,
        *,
        issue_catalog: IssueCandidateCatalog,
        citation_catalog: CitationCatalog,
    ) -> ValidatedReport:
        if not issue_catalog.analysis_sufficient or not issue_catalog.candidates:
            return ValidatedReport(
                decision_summary="No issues detected.",
                decision_rationale="The analysis found no issues.",
                decision_recommendation=None,
                decision_issue_handles=(),
                decision_citation_handles=(),
                action_items=(),
            )

        issue_lines: list[str] = []
        for c in issue_catalog.candidates:
            chs = ", ".join(str(h) for h in c.citation_handles)
            rhs = ", ".join(str(h) for h in c.requirement_handles)
            issue_lines.append(
                f"[{c.handle}] {c.category.value} ({c.severity_hint.value}): "
                f"{c.title} — {c.description} | citations: {chs} | requirements: {rhs}"
            )
        user_content = "Detected issues:\n" + "\n".join(issue_lines)

        messages = [
            ModelMessage(
                role=ModelMessageRole.SYSTEM,
                content=(
                    "You are a requirements review report generator. Based on detected issues, "
                    "produce a structured report with a decision (summary, rationale, optional "
                    "recommendation) and action items. Reference issues by handles (I1, I2...), "
                    "evidence by citation handles (E1, E2...). Do not invent issues, UUIDs, or "
                    "project IDs."
                ),
            ),
            ModelMessage(role=ModelMessageRole.USER, content=user_content),
        ]

        output: ReviewReportOutput = self._gateway.generate_structured(
            role=ModelRole.STANDARD,
            messages=messages,
            output_schema=ReviewReportOutput,
            context=ModelCallContext(
                trace_id=uuid4(),
                operation="report_generation",
                prompt_version=_PROMPT_VERSION,
                project_id=citation_catalog.project_id,
            ),
        )

        return validate_report_output(
            output,
            issue_catalog=issue_catalog,
            citation_catalog=citation_catalog,
        )
