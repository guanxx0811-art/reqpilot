"""Evidence Citation Handle 与确定性映射。

模型看到 E1..En 短 handle，确定性代码映射回本地 Evidence 标识。
模型不得看到数据库 UUID 或 project_id。
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ai.errors import (
    CrossProjectCitationError,
    CrossRunCitationError,
    DuplicateCitationHandleError,
    InvalidCitationHandleError,
    UnknownCitationHandleError,
)
from reqpilot.domain.evidence.entity import Evidence

_CITATION_HANDLE_PATTERN = re.compile(r"^E[1-9][0-9]*$")


@dataclass(frozen=True, slots=True)
class CitationHandle:
    """不可变 citation handle：E1, E2, ..."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise ValueError("value 必须为 str")
        stripped = self.value.strip()
        if not _CITATION_HANDLE_PATTERN.fullmatch(stripped):
            raise InvalidCitationHandleError(f"非法 citation handle: {stripped!r}")
        if len(stripped) > 10:
            raise InvalidCitationHandleError(f"citation handle 过长: {stripped!r}")
        object.__setattr__(self, "value", stripped)

    def __str__(self) -> str:
        return self.value

    def __hash__(self) -> int:
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, CitationHandle):
            return self.value == other.value
        return False


@dataclass(frozen=True, slots=True)
class CitationBinding:
    """一个 handle 到 Evidence 的不可变映射。"""

    handle: CitationHandle
    evidence_id: UUID
    project_id: UUID
    review_run_id: UUID
    text_snapshot: str
    reference_snapshot: str

    def __post_init__(self) -> None:
        if not isinstance(self.handle, CitationHandle):
            raise ValueError("handle 必须为 CitationHandle")
        if not isinstance(self.evidence_id, UUID):
            raise ValueError("evidence_id 必须为 UUID")
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.text_snapshot, str) or not self.text_snapshot.strip():
            raise ValueError("text_snapshot 不能为空白")
        if not isinstance(self.reference_snapshot, str) or not self.reference_snapshot.strip():
            raise ValueError("reference_snapshot 不能为空白")


@dataclass(frozen=True, slots=True)
class CitationCatalog:
    """不可变 citation 映射目录——按 Evidence 输入顺序分配 E1..En handle。"""

    bindings: tuple[CitationBinding, ...]
    project_id: UUID
    review_run_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")

        seen_ids: set[UUID] = set()
        seen_handles: set[CitationHandle] = set()
        for i, b in enumerate(self.bindings):
            if not isinstance(b, CitationBinding):
                raise ValueError(f"bindings[{i}] 必须为 CitationBinding")
            if b.evidence_id in seen_ids:
                raise ValueError(f"重复 Evidence.evidence_id: {b.evidence_id}")
            seen_ids.add(b.evidence_id)
            if b.handle in seen_handles:
                raise ValueError(f"重复 handle: {b.handle}")
            seen_handles.add(b.handle)
            if b.project_id != self.project_id:
                raise CrossProjectCitationError(
                    f"Evidence {b.evidence_id} project_id={b.project_id} "
                    f"与 catalog project_id={self.project_id} 不一致"
                )
            if b.review_run_id != self.review_run_id:
                raise CrossRunCitationError(
                    f"Evidence {b.evidence_id} review_run_id={b.review_run_id} "
                    f"与 catalog review_run_id={self.review_run_id} 不一致"
                )

    @classmethod
    def from_evidence_list(
        cls, evidence_list: Sequence[Evidence], project_id: UUID, review_run_id: UUID
    ) -> CitationCatalog:
        """从 Evidence 列表按顺序构建目录。"""
        bindings: list[CitationBinding] = []
        for i, ev in enumerate(evidence_list):
            handle = CitationHandle(f"E{i + 1}")
            bindings.append(
                CitationBinding(
                    handle=handle,
                    evidence_id=ev.id,
                    project_id=ev.project_id,
                    review_run_id=ev.review_run_id,
                    text_snapshot=ev.text_snapshot,
                    reference_snapshot=ev.reference_snapshot,
                )
            )
        return cls(bindings=tuple(bindings), project_id=project_id, review_run_id=review_run_id)

    def resolve(self, handle: CitationHandle) -> CitationBinding:
        """按 handle 查找绑定——未知时抛 UnknownCitationHandleError。"""
        for b in self.bindings:
            if b.handle == handle:
                return b
        raise UnknownCitationHandleError(f"未知 citation handle: {handle.value}")

    def resolve_handles(self, handles: Sequence[CitationHandle]) -> tuple[CitationBinding, ...]:
        """批量解析 handles——解析后按输入顺序返回对应 bindings。

        重复 handle 会导致 DuplicateCitationHandleError。
        """
        seen: set[CitationHandle] = set()
        result: list[CitationBinding] = []
        for h in handles:
            if h in seen:
                raise DuplicateCitationHandleError(f"重复 citation handle: {h.value}")
            seen.add(h)
            result.append(self.resolve(h))
        return tuple(result)

    def prompt_view(self) -> str:
        """生成 prompt 中展示的 citation 引用文本（不含 UUID）。"""
        lines: list[str] = []
        for b in self.bindings:
            lines.append(f"[{b.handle.value}] {b.text_snapshot}")
        return "\n".join(lines)

    def __len__(self) -> int:
        return len(self.bindings)
