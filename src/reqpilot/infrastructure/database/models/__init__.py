"""ORM models 注册，导入各 Record 以挂载到 Base.metadata。"""

from reqpilot.infrastructure.database.models.base import Base
from reqpilot.infrastructure.database.models.document import DocumentRecord
from reqpilot.infrastructure.database.models.document_chunk import DocumentChunkRecord
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord
from reqpilot.infrastructure.database.models.project import ProjectRecord

__all__ = [
    "Base",
    "DocumentChunkRecord",
    "DocumentRecord",
    "DocumentVersionRecord",
    "ProjectRecord",
]
