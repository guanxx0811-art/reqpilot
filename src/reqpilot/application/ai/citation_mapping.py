"""Evidence Citation Handle 与确定性映射。"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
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
        if not isinstance(self.value, str) or not _CITATION_HANDLE_PATTERN.fullmatch(self.value):
            raise InvalidCitationHandleError(f"非法 citation handle: {self.value!r}")
        if len(self.value) > 10:
            raise InvalidCitationHandleError(f"citation handle 过长: {self.value!r}")
        object.__setattr__(self, "value", self.value)

    def __str__(self) -> str:
        return self.value

    def __hash__(self) -> int:
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, CitationHandle):
            return self.value == other.value
        return False


def _make_handle(i: int) -> CitationHandle:
    return CitationHandle(f"E{i}")


@dataclass(frozen=True, slots=True)
class CitationBinding:
    """handle 到 Evidence 标识的不可变映射——仅 ID 字段，不含文本。"""

    handle: CitationHandle
    evidence_id: UUID
    project_id: UUID
    review_run_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.handle, CitationHandle):
            raise ValueError("handle 必须为 CitationHandle")
        if not isinstance(self.evidence_id, UUID):
            raise ValueError("evidence_id 必须为 UUID")
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")


@dataclass(frozen=True, slots=True, repr=False)
class PromptCitation:
    """模型 prompt 中展示的 Evidence 视图——不含数据库 UUID。"""

    handle: CitationHandle
    text_snapshot: str = field(repr=False)
    reference_snapshot: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.handle, CitationHandle):
            raise ValueError("handle 必须为 CitationHandle")
        if not isinstance(self.text_snapshot, str) or not self.text_snapshot.strip():
            raise ValueError("text_snapshot 不能为空白")
        if not isinstance(self.reference_snapshot, str) or not self.reference_snapshot.strip():
            raise ValueError("reference_snapshot 不能为空白")


@dataclass(frozen=True, slots=True)
class CitationCatalog:
    """不可变 citation 映射目录——按 Evidence 输入顺序分配 E1..En handle。"""

    bindings: tuple[CitationBinding, ...]
    prompt_items: tuple[PromptCitation, ...]
    project_id: UUID
    review_run_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if len(self.bindings) != len(self.prompt_items):
            raise ValueError("bindings 与 prompt_items 长度不一致")

        seen_handles: set[CitationHandle] = set()
        seen_ids: set[UUID] = set()

        for i, (b, p) in enumerate(zip(self.bindings, self.prompt_items, strict=True)):
            if not isinstance(b, CitationBinding):
                raise ValueError(f"bindings[{i}] 必须为 CitationBinding")
            if not isinstance(p, PromptCitation):
                raise ValueError(f"prompt_items[{i}] 必须为 PromptCitation")

            # handle 对齐
            if b.handle != p.handle:
                raise ValueError(
                    f"bindings[{i}].handle={b.handle} 与 prompt_items[{i}].handle={p.handle} 不一致"
                )

            # 顺序验证
            expected = _make_handle(i + 1)
            if b.handle != expected:
                raise ValueError(
                    f"bindings[{i}] handle 必须为 {expected.value}，实际: {b.handle.value}"
                )

            if b.handle in seen_handles:
                raise ValueError(f"重复 handle: {b.handle}")
            seen_handles.add(b.handle)

            if b.evidence_id in seen_ids:
                raise ValueError(f"重复 Evidence.evidence_id: {b.evidence_id}")
            seen_ids.add(b.evidence_id)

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
        prompt_items: list[PromptCitation] = []
        for i, ev in enumerate(evidence_list):
            h = _make_handle(i + 1)
            bindings.append(
                CitationBinding(
                    handle=h,
                    evidence_id=ev.id,
                    project_id=ev.project_id,
                    review_run_id=ev.review_run_id,
                )
            )
            prompt_items.append(
                PromptCitation(
                    handle=h,
                    text_snapshot=ev.text_snapshot,
                    reference_snapshot=ev.reference_snapshot,
                )
            )
        return cls(
            bindings=tuple(bindings),
            prompt_items=tuple(prompt_items),
            project_id=project_id,
            review_run_id=review_run_id,
        )

    def resolve(self, handle: CitationHandle) -> CitationBinding:
        for b in self.bindings:
            if b.handle == handle:
                return b
        raise UnknownCitationHandleError(f"未知 citation handle: {handle.value}")

    def resolve_handles(self, handles: Sequence[CitationHandle]) -> tuple[CitationBinding, ...]:
        seen: set[CitationHandle] = set()
        result: list[CitationBinding] = []
        for h in handles:
            if h in seen:
                raise DuplicateCitationHandleError(f"重复 citation handle: {h.value}")
            seen.add(h)
            result.append(self.resolve(h))
        return tuple(result)

    def __len__(self) -> int:
        return len(self.bindings)
