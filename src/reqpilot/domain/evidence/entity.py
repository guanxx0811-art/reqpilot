"""Evidence 与 RequirementVersionEvidence 领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import EvidenceRelation


@dataclass(frozen=True, slots=True)
class Evidence:
    """一次 ReviewRun 使用的不可变来源快照。

    不保存 requirement_id 或 relation——relation 在 RequirementVersionEvidence 关联上。
    """

    project_id: UUID
    review_run_id: UUID
    document_id: UUID
    document_version_id: UUID
    chunk_id: UUID
    chunk_index: int
    text_snapshot: str
    reference_snapshot: str
    source_type: str
    id: UUID = field(default_factory=uuid4)
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.document_id, UUID):
            raise ValueError("document_id 必须为 UUID")
        if not isinstance(self.document_version_id, UUID):
            raise ValueError("document_version_id 必须为 UUID")
        if not isinstance(self.chunk_id, UUID):
            raise ValueError("chunk_id 必须为 UUID")
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        if isinstance(self.chunk_index, bool):
            raise ValueError("chunk_index 不允许 bool")
        if not isinstance(self.chunk_index, int):
            raise ValueError("chunk_index 必须为 int")
        if self.chunk_index < 0:
            raise ValueError("chunk_index 必须 >= 0")

        # text_snapshot
        if not isinstance(self.text_snapshot, str) or not self.text_snapshot.strip():
            raise ValueError("text_snapshot 不能为空白")
        object.__setattr__(self, "text_snapshot", self.text_snapshot.strip())

        # reference_snapshot
        if not isinstance(self.reference_snapshot, str) or not self.reference_snapshot.strip():
            raise ValueError("reference_snapshot 不能为空白")
        object.__setattr__(self, "reference_snapshot", self.reference_snapshot.strip())

        if not isinstance(self.source_type, str) or not self.source_type.strip():
            raise ValueError("source_type 不能为空白")
        object.__setattr__(self, "source_type", self.source_type.strip())

        # page_number
        if self.page_number is not None:
            if isinstance(self.page_number, bool):
                raise ValueError("page_number 不允许 bool")
            if not isinstance(self.page_number, int):
                raise ValueError("page_number 必须为 int")
            if self.page_number <= 0:
                raise ValueError("page_number 必须 > 0")

        # slide_number
        if self.slide_number is not None:
            if isinstance(self.slide_number, bool):
                raise ValueError("slide_number 不允许 bool")
            if not isinstance(self.slide_number, int):
                raise ValueError("slide_number 必须为 int")
            if self.slide_number <= 0:
                raise ValueError("slide_number 必须 > 0")

        # heading_path
        from collections.abc import Sequence

        if not isinstance(self.heading_path, Sequence) or isinstance(self.heading_path, str):
            raise ValueError("heading_path 必须为序列")
        hp: list[str] = []
        for item in self.heading_path:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("heading_path 每项必须为非空白字符串")
            hp.append(item)
        object.__setattr__(self, "heading_path", tuple(hp))


@dataclass(frozen=True, slots=True)
class RequirementVersionEvidence:
    """RequirementVersion 与 Evidence 的关联关系。

    relation 位于关联上。同一 pair 不允许多个冲突 relation。
    """

    project_id: UUID
    requirement_version_id: UUID
    evidence_id: UUID
    relation: EvidenceRelation
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.requirement_version_id, UUID):
            raise ValueError("requirement_version_id 必须为 UUID")
        if not isinstance(self.evidence_id, UUID):
            raise ValueError("evidence_id 必须为 UUID")
        if not isinstance(self.relation, EvidenceRelation):
            raise ValueError(
                f"relation 必须为 EvidenceRelation，实际: {type(self.relation).__name__}"
            )
