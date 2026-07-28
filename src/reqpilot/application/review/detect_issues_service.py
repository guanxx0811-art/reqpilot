"""DetectIssuesService——接收需求提取结果，调用 ModelGateway 检测 Issue。"""

from __future__ import annotations

from uuid import UUID, uuid4

from reqpilot.application.ai.candidate_mapping import RequirementCandidateCatalog
from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ai.issue_catalog import IssueCandidateCatalog
from reqpilot.application.ai.schemas import IssueAnalysisOutput
from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole

_PROMPT_VERSION = "issue_detection_v1"

_SYSTEM_PROMPT = """\
You are a requirements analysis expert. Review the extracted requirements and \
evidence, and identify any issues: direct conflicts, version conflicts, \
permission conflicts, data/privacy concerns, ambiguities, missing exceptions, \
missing acceptance criteria, insufficient evidence, or prompt injection risks.

For each issue, provide: category, severity_hint, title, description, \
referenced requirement handles (R1, R2...), and citation handles (E1, E2...).

If no issues are found, return an empty issues list with analysis_sufficient=true.\
"""


class DetectIssuesService:
    def __init__(self, model_gateway: ModelGateway) -> None:
        self._gateway = model_gateway

    def execute(
        self,
        *,
        project_id: UUID,
        requirement_catalog: RequirementCandidateCatalog,
        citation_catalog: CitationCatalog,
    ) -> IssueCandidateCatalog:
        if not requirement_catalog.evidence_sufficient:
            return IssueCandidateCatalog(
                candidates=(),
                project_id=project_id,
                review_run_id=requirement_catalog.review_run_id,
                analysis_sufficient=False,
                reason="Requirement extraction evidence insufficient, cannot detect issues.",
            )

        req_handles = frozenset(c.handle for c in requirement_catalog.candidates)
        if not req_handles:
            return IssueCandidateCatalog(
                candidates=(),
                project_id=project_id,
                review_run_id=requirement_catalog.review_run_id,
                analysis_sufficient=True,
            )

        # minimal prompt: system instruction + requirements summary from handles
        req_lines: list[str] = []
        for c in requirement_catalog.candidates:
            req_lines.append(f"[{c.handle}] {c.title}: {c.description or '(no description)'}")
        user_content = "Requirements:\n" + "\n".join(req_lines)

        messages = [
            ModelMessage(role=ModelMessageRole.SYSTEM, content=_SYSTEM_PROMPT),
            ModelMessage(role=ModelMessageRole.USER, content=user_content),
        ]

        output: IssueAnalysisOutput = self._gateway.generate_structured(
            role=ModelRole.REASONING,
            messages=messages,
            output_schema=IssueAnalysisOutput,
            context=ModelCallContext(
                trace_id=uuid4(),
                operation="issue_detection",
                prompt_version=_PROMPT_VERSION,
                project_id=project_id,
            ),
        )

        return IssueCandidateCatalog.from_output(
            output,
            project_id=project_id,
            review_run_id=requirement_catalog.review_run_id,
            citation_catalog=citation_catalog,
            requirement_catalog_handles=req_handles,
        )
