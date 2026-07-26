"""ORM models 注册，导入各 Record 以挂载到 Base.metadata。"""

from reqpilot.infrastructure.database.models.base import Base
from reqpilot.infrastructure.database.models.document import DocumentRecord
from reqpilot.infrastructure.database.models.document_chunk import DocumentChunkRecord
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord
from reqpilot.infrastructure.database.models.evidence import EvidenceRecord
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.requirement_version import RequirementVersionRecord
from reqpilot.infrastructure.database.models.requirement_version_evidence import (
    RequirementVersionEvidenceRecord,
)
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.review_run_source import ReviewRunSourceRecord

__all__ = [
    "Base",
    "DocumentChunkRecord",
    "DocumentRecord",
    "DocumentVersionRecord",
    "EvidenceRecord",
    "ProjectRecord",
    "RequirementRecord",
    "RequirementVersionEvidenceRecord",
    "RequirementVersionRecord",
    "ReviewRunRecord",
    "ReviewRunSourceRecord",
]
