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
        """批量创建 Evidence，使用 INSERT ... ON CONFLICT DO NOTHING 保证并发安全。

        相同 (review_run_id, chunk_id) 重试时：
        - 相同完整快照 → 幂等返回已存在记录。
        - 不同快照 → ConflictError。
        """
        ...

    def get_by_id(self, project_id: UUID, evidence_id: UUID) -> Evidence | None: ...

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[Evidence]:
        """按 review_run_id 列出所有 Evidence，按 chunk_index ASC、id ASC。"""
        ...

    def link_to_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
        links: Sequence[RequirementVersionEvidence],
    ) -> None:
        """建立 RequirementVersion ↔ Evidence 关联。

        使用 INSERT ... ON CONFLICT DO NOTHING 保证并发安全。
        相同 pair 相同 relation → 幂等。
        相同 pair 不同 relation → ConflictError。
        参数 project_id / requirement_version_id 与 link 不一致 → ValidationError。
        """
        ...

    def list_for_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
    ) -> list[tuple[Evidence, EvidenceRelation]]:
        """获取某个 RequirementVersion 的全部关联 Evidence，排序稳定。"""
        ...
