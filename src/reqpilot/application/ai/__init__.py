"""Phase 5 Application AI 层——结构化输出契约与 citation/candidate 映射。"""

from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    HandledRequirementCandidate,
    RequirementCandidateCatalog,
)
from reqpilot.application.ai.citation_mapping import (
    CitationBinding,
    CitationCatalog,
    CitationHandle,
    PromptCitation,
)
from reqpilot.application.ai.errors import (
    CandidateError,
    CitationError,
    CitationMappingError,
    CrossProjectCitationError,
    CrossRunCitationError,
    DuplicateCitationHandleError,
    DuplicateRequirementCandidateError,
    InvalidCandidateCountError,
    InvalidCitationHandleError,
    UnknownCitationHandleError,
)
from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
)

__all__ = [
    "CandidateError",
    "CandidateHandle",
    "CitationBinding",
    "CitationCatalog",
    "CitationError",
    "CitationHandle",
    "CitationMappingError",
    "CrossProjectCitationError",
    "CrossRunCitationError",
    "DuplicateCitationHandleError",
    "DuplicateRequirementCandidateError",
    "HandledRequirementCandidate",
    "InvalidCandidateCountError",
    "InvalidCitationHandleError",
    "PromptCitation",
    "RequirementCandidateCatalog",
    "RequirementCandidateSchema",
    "RequirementExtractionOutput",
    "UnknownCitationHandleError",
]
