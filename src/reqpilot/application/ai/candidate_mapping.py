"""Requirement Candidate Handle 与确定性映射。

模型输出 Pydantic Schema → validation → citation resolution → R handle 分配。
模型不得生成数据库 UUID，也不得自行生成 R handle。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ai.citation_mapping import CitationCatalog, CitationHandle
from reqpilot.application.ai.errors import (
    DuplicateRequirementCandidateError,
    InvalidCandidateCountError,
)
from reqpilot.application.ai.schemas import RequirementExtractionOutput
from reqpilot.domain.enums import RequirementType, RiskLevel

_CANDIDATE_HANDLE_PATTERN = re.compile(r"^R[1-9][0-9]*$")
_MAX_CANDIDATES = 50


@dataclass(frozen=True, slots=True)
class CandidateHandle:
    """不可变 candidate handle：R1, R2, ... 系统分配，非模型生成。"""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not _CANDIDATE_HANDLE_PATTERN.fullmatch(self.value):
            raise ValueError(f"非法 candidate handle: {self.value!r}")
        object.__setattr__(self, "value", self.value)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class HandledRequirementCandidate:
    """系统分配 handle 后的需求候选——不含数据库 UUID、origin_key 或 project_id。"""

    handle: CandidateHandle
    title: str
    requirement_type: RequirementType
    description: str | None = None
    user_role: str | None = None
    scenario: str | None = None
    expected_behavior: str | None = None
    business_rules: tuple[str, ...] = ()
    acceptance_criteria: tuple[str, ...] = ()
    risk_level: RiskLevel = RiskLevel.MEDIUM
    confidence: float | None = None
    citation_handles: tuple[CitationHandle, ...] = ()
    resolved_evidence_ids: tuple[UUID, ...] = ()

    def fingerprint(self) -> str:
        """确定性 fingerprint——用于完全相同重复检测。"""
        parts: list[str] = [
            self.title.strip().casefold(),
            self.requirement_type.value,
            self.description.strip().casefold() if self.description else "",
            self.user_role.strip().casefold() if self.user_role else "",
            self.scenario.strip().casefold() if self.scenario else "",
            self.expected_behavior.strip().casefold() if self.expected_behavior else "",
            self.risk_level.value,
            str(self.confidence) if self.confidence is not None else "",
        ]
        parts.extend(sorted(br.strip().casefold() for br in self.business_rules))
        parts.extend(sorted(ac.strip().casefold() for ac in self.acceptance_criteria))
        parts.extend(sorted(str(eid) for eid in self.resolved_evidence_ids))
        raw = "|".join(parts)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class RequirementCandidateCatalog:
    """不可变候选目录——模型输出经 Pydantic validation + citation resolution + handle 分配。"""

    candidates: tuple[HandledRequirementCandidate, ...]
    project_id: UUID
    evidence_sufficient: bool
    insufficient_evidence_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if len(self.candidates) > _MAX_CANDIDATES:
            raise InvalidCandidateCountError(
                f"候选数量 {len(self.candidates)} 超出上限 {_MAX_CANDIDATES}"
            )
        seen_handles: set[CandidateHandle] = set()
        seen_fingerprints: set[str] = set()
        for c in self.candidates:
            if not isinstance(c, HandledRequirementCandidate):
                raise ValueError("candidates 元素必须为 HandledRequirementCandidate")
            if c.handle in seen_handles:
                raise ValueError(f"重复 candidate handle: {c.handle}")
            seen_handles.add(c.handle)
            fp = c.fingerprint()
            if fp in seen_fingerprints:
                raise DuplicateRequirementCandidateError(f"完全相同候选重复: handle={c.handle}")
            seen_fingerprints.add(fp)

    @classmethod
    def from_output(
        cls,
        output: RequirementExtractionOutput,
        citation_catalog: CitationCatalog,
        project_id: UUID,
    ) -> RequirementCandidateCatalog:
        """唯一入口——从模型输出直接构建 catalog。

        流程：输出已完成 Pydantic validation →
        若 evidence_sufficient=false 返回空 catalog。
        遍历 candidates → 解析 citation handles → 分配 R handles → 去重。
        """
        if not output.evidence_sufficient:
            return cls(
                candidates=(),
                project_id=project_id,
                evidence_sufficient=False,
                insufficient_evidence_reason=output.insufficient_evidence_reason,
            )

        handled: list[HandledRequirementCandidate] = []
        for i, c in enumerate(output.candidates):
            # citation resolution
            citation_handles = [CitationHandle(cid) for cid in c.citation_ids]
            bindings = citation_catalog.resolve_handles(citation_handles)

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
                    business_rules=tuple(c.business_rules),
                    acceptance_criteria=tuple(c.acceptance_criteria),
                    risk_level=c.risk_level,
                    confidence=c.confidence,
                    citation_handles=tuple(citation_handles),
                    resolved_evidence_ids=tuple(b.evidence_id for b in bindings),
                )
            )

        return cls(
            candidates=tuple(handled),
            project_id=project_id,
            evidence_sufficient=True,
        )

    def __len__(self) -> int:
        return len(self.candidates)
