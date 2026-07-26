"""Evidence Repository Protocol。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.enums import EvidenceRelation
from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence


class EvidenceRepository(Protocol):
    """Evidence 持久化端口。"""

    def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
        """批量创建 Evidence，单事务内。

        相同 (review_run_id, chunk_id) 重试时必须幂等——identical snapshot return existing。
        若已存在但内容不一致，抛 ConflictError。
        """
        ...

    def get_by_id(self, project_id: UUID, evidence_id: UUID) -> Evidence | None: ...

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[Evidence]:
        """按 review_run_id 列出所有 Evidence，按 chunk_index ASC。"""
        ...

    def link_to_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
        links: Sequence[RequirementVersionEvidence],
    ) -> None:
        """建立 RequirementVersion ↔ Evidence 关联。

        相同 pair 重试幂等。相同 pair 不同 relation 抛 ConflictError。
        """
        ...

    def list_for_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
    ) -> list[tuple[Evidence, EvidenceRelation]]:
        """获取某个 RequirementVersion 的全部关联 Evidence。"""
        ...
