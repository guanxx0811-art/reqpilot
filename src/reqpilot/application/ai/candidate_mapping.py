"""Requirement Candidate Handle 与确定性映射。

模型输出 Pydantic Schema → validation → 系统分配 R1..Rn handle。
模型不得生成数据库 UUID，也不得自行生成 R handle。
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from reqpilot.application.ai.errors import InvalidCandidateCountError

_CANDIDATE_HANDLE_PATTERN = re.compile(r"^R[1-9][0-9]*$")
_MAX_CANDIDATES = 50


@dataclass(frozen=True, slots=True)
class CandidateHandle:
    """不可变 candidate handle：R1, R2, ..."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not _CANDIDATE_HANDLE_PATTERN.fullmatch(self.value):
            raise ValueError(f"非法 candidate handle: {self.value!r}")
        object.__setattr__(self, "value", self.value)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class HandledRequirementCandidate:
    """系统分配 handle 后的需求候选——handle 由系统生成，非模型输出。

    字段与 RequirementVersion 兼容，但不含 id/requirement_id/version_number 等系统字段。
    """

    handle: CandidateHandle
    title: str
    requirement_type: str
    description: str | None = None
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: tuple[str, ...] = ()
    acceptance_criteria: tuple[str, ...] = ()
    risk_level: str = "medium"
    confidence: float | None = None
    citation_ids: tuple[str, ...] = ()
    insufficient_evidence: bool = False
    insufficient_evidence_reason: str | None = None
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if isinstance(self.insufficient_evidence, int) and not isinstance(
            self.insufficient_evidence, bool
        ):
            raise ValueError("insufficient_evidence 必须为 bool")
        if self.insufficient_evidence and self.citation_ids:
            raise ValueError("insufficient_evidence=true 时 citation_ids 必须为空")
        if not self.insufficient_evidence and not self.citation_ids:
            raise ValueError("insufficient_evidence=false 时 citation_ids 不能为空")
        if self.insufficient_evidence and self.insufficient_evidence_reason is None:
            raise ValueError("insufficient_evidence=true 时 insufficient_evidence_reason 不能为空")


@dataclass(frozen=True, slots=True)
class RequirementCandidateCatalog:
    """不可变候选目录——模型输出经 Pydantic validation + handle 分配后构建。"""

    candidates: tuple[HandledRequirementCandidate, ...]
    project_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if len(self.candidates) > _MAX_CANDIDATES:
            raise InvalidCandidateCountError(
                f"候选数量 {len(self.candidates)} 超出上限 {_MAX_CANDIDATES}"
            )
        seen_handles: set[CandidateHandle] = set()
        for c in self.candidates:
            if not isinstance(c, HandledRequirementCandidate):
                raise ValueError("candidates 元素必须为 HandledRequirementCandidate")
            if c.handle in seen_handles:
                raise ValueError(f"重复 candidate handle: {c.handle}")
            seen_handles.add(c.handle)
            if c.insufficient_evidence and c.citation_ids:
                raise ValueError("insufficient_evidence=true 时 citation_ids 必须为空")
            if not c.insufficient_evidence and not c.citation_ids:
                raise ValueError("insufficient_evidence=false 时 citation_ids 不能为空")
            if c.insufficient_evidence and c.insufficient_evidence_reason is None:
                raise ValueError(
                    "insufficient_evidence=true 时 insufficient_evidence_reason 不能为空"
                )

    @classmethod
    def from_candidates(
        cls,
        candidates: Sequence[HandledRequirementCandidate],
        project_id: UUID,
    ) -> RequirementCandidateCatalog:
        """从已分配 handle 的候选列表构建目录——handle 按顺序从 R1 开始。"""
        handled: list[HandledRequirementCandidate] = []
        for i, c in enumerate(candidates):
            handle = CandidateHandle(f"R{i + 1}")
            handled.append(
                HandledRequirementCandidate(
                    handle=handle,
                    title=c.title,
                    requirement_type=c.requirement_type,
                    description=c.description,
                    user_role=c.user_role,
                    scenario=c.scenario,
                    expected_behavior=c.expected_behavior,
                    business_rules=c.business_rules,
                    acceptance_criteria=c.acceptance_criteria,
                    risk_level=c.risk_level,
                    confidence=c.confidence,
                    citation_ids=c.citation_ids,
                    insufficient_evidence=c.insufficient_evidence,
                    insufficient_evidence_reason=c.insufficient_evidence_reason,
                    id=c.id,
                )
            )
        return cls(candidates=tuple(handled), project_id=project_id)

    def __len__(self) -> int:
        return len(self.candidates)

    def get_by_handle(self, handle: CandidateHandle) -> HandledRequirementCandidate | None:
        for c in self.candidates:
            if c.handle == handle:
                return c
        return None
