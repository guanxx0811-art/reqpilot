"""Phase 5 Application AI 层——结构化输出契约与 citation/candidate 映射。

模型看到 E1..En / R1..Rn 短 handle，确定性代码映射回本地标识。
模型不得看到数据库 UUID 或 project_id。
"""

from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    HandledRequirementCandidate,
    RequirementCandidateCatalog,
)
from reqpilot.application.ai.citation_mapping import (
    CitationBinding,
    CitationCatalog,
    CitationHandle,
)
from reqpilot.application.ai.errors import (
    CitationError,
    CrossProjectCitationError,
    CrossRunCitationError,
    DuplicateCitationHandleError,
    InvalidCandidateCountError,
    InvalidCitationHandleError,
    UnknownCitationHandleError,
)
from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
    ReviewIssueAnalysisOutput,
    ReviewIssueItem,
)

__all__ = [
    "CandidateHandle",
    "CitationBinding",
    "CitationCatalog",
    "CitationError",
    "CitationHandle",
    "CrossProjectCitationError",
    "CrossRunCitationError",
    "DuplicateCitationHandleError",
    "HandledRequirementCandidate",
    "InvalidCandidateCountError",
    "InvalidCitationHandleError",
    "RequirementCandidateCatalog",
    "RequirementCandidateSchema",
    "RequirementExtractionOutput",
    "ReviewIssueAnalysisOutput",
    "ReviewIssueItem",
    "UnknownCitationHandleError",
]
