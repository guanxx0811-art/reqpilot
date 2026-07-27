"""Requirement Candidate Handle 与确定性映射。"""

from __future__ import annotations

import hashlib
import json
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


def _make_handle(i: int) -> CandidateHandle:
    return CandidateHandle(f"R{i}")


@dataclass(frozen=True, slots=True)
class HandledRequirementCandidate:
    """系统分配 handle 后的需求候选——不含数据库 UUID。"""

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

    def __post_init__(self) -> None:
        if not isinstance(self.handle, CandidateHandle):
            raise ValueError("handle 必须为 CandidateHandle")
        if not isinstance(self.requirement_type, RequirementType):
            raise ValueError("requirement_type 必须为 RequirementType")
        if not isinstance(self.risk_level, RiskLevel):
            raise ValueError("risk_level 必须为 RiskLevel")
        if not self.title or not self.title.strip():
            raise ValueError("title 不能为空")
        if not self.citation_handles:
            raise ValueError("citation_handles 不能为空")
        if not self.resolved_evidence_ids:
            raise ValueError("resolved_evidence_ids 不能为空")
        if len(self.citation_handles) != len(self.resolved_evidence_ids):
            raise ValueError("citation_handles 与 resolved_evidence_ids 数量不一致")
        import math

        if self.confidence is not None and (
            not math.isfinite(self.confidence) or not (0.0 <= self.confidence <= 1.0)
        ):
            raise ValueError(f"confidence 必须在 0.0-1.0，实际: {self.confidence}")
        if isinstance(self.confidence, bool):
            raise ValueError("confidence 不允许 bool")

        dup_ch = set(self.citation_handles)
        if len(dup_ch) != len(self.citation_handles):
            raise ValueError("citation_handles 不允许重复")
        dup_ev = set(self.resolved_evidence_ids)
        if len(dup_ev) != len(self.resolved_evidence_ids):
            raise ValueError("resolved_evidence_ids 不允许重复")

    def fingerprint(self) -> str:
        """Canonical JSON SHA-256 fingerprint——完全相同重复检测。"""
        payload: dict[str, object] = {
            "title": self.title.strip().casefold(),
            "requirement_type": self.requirement_type.value,
            "description": self.description.strip().casefold() if self.description else "",
            "user_role": self.user_role.strip().casefold() if self.user_role else "",
            "scenario": self.scenario.strip().casefold() if self.scenario else "",
            "expected_behavior": (
                self.expected_behavior.strip().casefold() if self.expected_behavior else ""
            ),
            "business_rules": sorted(br.strip().casefold() for br in self.business_rules),
            "acceptance_criteria": sorted(ac.strip().casefold() for ac in self.acceptance_criteria),
            "risk_level": self.risk_level.value,
            "confidence": self.confidence,
            "resolved_evidence_ids": sorted(str(eid) for eid in self.resolved_evidence_ids),
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class RequirementCandidateCatalog:
    """不可变候选目录。project_id/review_run_id 从 CitationCatalog 派生。"""

    candidates: tuple[HandledRequirementCandidate, ...]
    project_id: UUID
    review_run_id: UUID
    evidence_sufficient: bool
    insufficient_evidence_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if isinstance(self.evidence_sufficient, int) and not isinstance(
            self.evidence_sufficient, bool
        ):
            raise ValueError("evidence_sufficient 必须为 bool")
        if not self.evidence_sufficient:
            if self.candidates:
                raise ValueError("evidence_sufficient=false 时 candidates 必须为空")
            if (
                not self.insufficient_evidence_reason
                or not self.insufficient_evidence_reason.strip()
            ):
                raise ValueError(
                    "evidence_sufficient=false 时 insufficient_evidence_reason 不能为空"
                )
            return
        # sufficient
        if self.insufficient_evidence_reason is not None:
            raise ValueError("evidence_sufficient=true 时 insufficient_evidence_reason 必须为 None")
        if len(self.candidates) > _MAX_CANDIDATES:
            raise InvalidCandidateCountError(
                f"候选数量 {len(self.candidates)} 超出上限 {_MAX_CANDIDATES}"
            )
        # R handle 连续性
        for i, c in enumerate(self.candidates):
            expected = _make_handle(i + 1)
            if c.handle != expected:
                raise ValueError(
                    f"candidates[{i}] handle 必须为 {expected.value}，实际: {c.handle.value}"
                )
        seen_fingerprints: set[str] = set()
        for c in self.candidates:
            fp = c.fingerprint()
            if fp in seen_fingerprints:
                raise DuplicateRequirementCandidateError(f"完全相同候选重复: handle={c.handle}")
            seen_fingerprints.add(fp)

    @classmethod
    def from_output(
        cls,
        output: RequirementExtractionOutput,
        citation_catalog: CitationCatalog,
    ) -> RequirementCandidateCatalog:
        """唯一入口——从模型输出直接构建 catalog。

        project_id 和 review_run_id 从 citation_catalog 派生，调用方不能覆盖。
        """
        project_id = citation_catalog.project_id
        review_run_id = citation_catalog.review_run_id

        if not output.evidence_sufficient:
            return cls(
                candidates=(),
                project_id=project_id,
                review_run_id=review_run_id,
                evidence_sufficient=False,
                insufficient_evidence_reason=output.insufficient_evidence_reason,
            )

        handled: list[HandledRequirementCandidate] = []
        for i, c in enumerate(output.candidates):
            citation_handles = [CitationHandle(cid) for cid in c.citation_ids]
            bindings = citation_catalog.resolve_handles(citation_handles)
            handled.append(
                HandledRequirementCandidate(
                    handle=_make_handle(i + 1),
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
            review_run_id=review_run_id,
            evidence_sufficient=True,
        )

    def __len__(self) -> int:
        return len(self.candidates)
