"""Issue Candidate Handle 与确定性映射。

与 CitationCatalog / RequirementCandidateCatalog 风格一致。
系统按输入顺序分配 I1..In handle，生成 canonical JSON fingerprint 去重。
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ai.candidate_mapping import CandidateHandle
from reqpilot.application.ai.citation_mapping import CitationCatalog, CitationHandle
from reqpilot.application.ai.errors import (
    DuplicateCitationHandleError,
    DuplicateIssueCandidateError,
    DuplicateIssueHandleError,
    InvalidIssueCountError,
    InvalidIssueHandleError,
    IssueHandleResolutionError,
    UnknownCitationHandleError,
)
from reqpilot.application.ai.schemas import IssueAnalysisOutput
from reqpilot.domain.enums import IssueCategory, IssueSeverity

_ISSUE_HANDLE_PATTERN = re.compile(r"^I[1-9][0-9]*$")
_MAX_ISSUES = 50


# ------------------------------------------------------------------ #
# Handle
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class IssueHandle:
    """不可变 issue handle：I1, I2, ... 系统分配，非模型生成。"""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not _ISSUE_HANDLE_PATTERN.fullmatch(self.value):
            raise InvalidIssueHandleError(f"非法 issue handle: {self.value!r}")
        object.__setattr__(self, "value", self.value)

    def __str__(self) -> str:
        return self.value

    def __hash__(self) -> int:
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, IssueHandle):
            return self.value == other.value
        return False


def _make_handle(i: int) -> IssueHandle:
    return IssueHandle(f"I{i}")


# ------------------------------------------------------------------ #
# Binding
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class IssueBinding:
    """handle 到关联引用的不可变映射——仅含 handle，不含完整实体。"""

    handle: IssueHandle
    citation_handles: tuple[CitationHandle, ...]
    requirement_handles: tuple[CandidateHandle, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.handle, IssueHandle):
            raise ValueError("handle 必须为 IssueHandle")
        for i, ch in enumerate(self.citation_handles):
            if not isinstance(ch, CitationHandle):
                raise ValueError(f"citation_handles[{i}] 必须为 CitationHandle")
        for i, rh in enumerate(self.requirement_handles):
            if not isinstance(rh, CandidateHandle):
                raise ValueError(f"requirement_handles[{i}] 必须为 CandidateHandle")
        if not self.citation_handles and not self.requirement_handles:
            raise ValueError("citation_handles 与 requirement_handles 至少一个非空")


# ------------------------------------------------------------------ #
# HandledIssueCandidate
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class HandledIssueCandidate:
    """系统分配 I handle 后的 Issue 候选——不含数据库 UUID。"""

    handle: IssueHandle
    category: IssueCategory
    severity_hint: IssueSeverity
    title: str
    description: str
    citation_handles: tuple[CitationHandle, ...]
    requirement_handles: tuple[CandidateHandle, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.handle, IssueHandle):
            raise ValueError("handle 必须为 IssueHandle")
        if not isinstance(self.category, IssueCategory):
            raise ValueError("category 必须为 IssueCategory")
        if not isinstance(self.severity_hint, IssueSeverity):
            raise ValueError("severity_hint 必须为 IssueSeverity")
        if not self.title or not self.title.strip():
            raise ValueError("title 不能为空")
        if not self.description or not self.description.strip():
            raise ValueError("description 不能为空")
        if not self.citation_handles and not self.requirement_handles:
            raise ValueError("citation_handles 与 requirement_handles 至少一个非空")

        # 去重检查
        if len(set(self.citation_handles)) != len(self.citation_handles):
            raise ValueError("citation_handles 不允许重复")
        if len(set(self.requirement_handles)) != len(self.requirement_handles):
            raise ValueError("requirement_handles 不允许重复")

    def fingerprint(self) -> str:
        """Canonical JSON SHA-256 fingerprint——完全相同重复检测。

        severity_hint 不参与 fingerprint（模型评分可能浮动），
        仅 category、title、description 和引用 handles 决定 identity。
        """
        payload: dict[str, object] = {
            "category": self.category.value,
            "title": self.title.strip().casefold(),
            "description": self.description.strip().casefold(),
            "citation_handles": sorted(str(ch) for ch in self.citation_handles),
            "requirement_handles": sorted(str(rh) for rh in self.requirement_handles),
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ #
# IssueCandidateCatalog
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class IssueCandidateCatalog:
    """不可变 Issue 候选目录。project_id/review_run_id 从外部上下文派生。"""

    candidates: tuple[HandledIssueCandidate, ...]
    project_id: UUID
    review_run_id: UUID
    analysis_sufficient: bool
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if type(self.analysis_sufficient) is not bool:
            raise ValueError("analysis_sufficient 必须为 bool")

        if not self.analysis_sufficient:
            if self.candidates:
                raise ValueError("analysis_sufficient=false 时 candidates 必须为空")
            if not self.reason or not self.reason.strip():
                raise ValueError("analysis_sufficient=false 时 reason 不能为空")
            return

        # sufficient
        if self.reason is not None:
            raise ValueError("analysis_sufficient=true 时 reason 必须为 None")
        if len(self.candidates) > _MAX_ISSUES:
            raise InvalidIssueCountError(
                f"Issue 候选数量 {len(self.candidates)} 超出上限 {_MAX_ISSUES}"
            )

        # I handle 连续性
        for i, c in enumerate(self.candidates):
            expected = _make_handle(i + 1)
            if c.handle != expected:
                raise ValueError(
                    f"candidates[{i}] handle 必须为 {expected.value}，实际: {c.handle.value}"
                )

        # 相同 fingerprint 去重
        seen_fingerprints: set[str] = set()
        for c in self.candidates:
            fp = c.fingerprint()
            if fp in seen_fingerprints:
                raise DuplicateIssueCandidateError(f"完全相同 Issue 候选重复: handle={c.handle}")
            seen_fingerprints.add(fp)

    @classmethod
    def from_output(
        cls,
        output: IssueAnalysisOutput,
        *,
        project_id: UUID,
        review_run_id: UUID,
        citation_catalog: CitationCatalog,
        requirement_catalog_handles: frozenset[CandidateHandle],
    ) -> IssueCandidateCatalog:
        """唯一入口——从模型输出直接构建 catalog。

        project_id 和 review_run_id 由调用方提供，不接受模型输出。
        citation_catalog 和 requirement_catalog_handles 用于 handle 存在性验证。
        """
        if not output.analysis_sufficient:
            return cls(
                candidates=(),
                project_id=project_id,
                review_run_id=review_run_id,
                analysis_sufficient=False,
                reason=output.reason,
            )

        handled: list[HandledIssueCandidate] = []
        for i, iss in enumerate(output.issues):
            # 解析 citation handles
            citation_handles: list[CitationHandle] = []
            seen_ch: set[CitationHandle] = set()
            for cid in iss.citation_ids:
                try:
                    ch = CitationHandle(cid)
                except Exception:
                    raise IssueHandleResolutionError(
                        f"Issue [{i}] 引用非法 citation handle: {cid!r}"
                    ) from None
                if ch in seen_ch:
                    raise DuplicateCitationHandleError(f"Issue [{i}] 重复 citation handle: {cid}")
                seen_ch.add(ch)
                # 验证存在
                try:
                    citation_catalog.resolve(ch)
                except UnknownCitationHandleError:
                    raise IssueHandleResolutionError(
                        f"Issue [{i}] 引用未知 citation handle: {cid}"
                    ) from None
                citation_handles.append(ch)

            # 解析 requirement handles
            requirement_handles: list[CandidateHandle] = []
            seen_rh: set[CandidateHandle] = set()
            for rh_str in iss.requirement_handles:
                try:
                    rh = CandidateHandle(rh_str)
                except Exception:
                    raise IssueHandleResolutionError(
                        f"Issue [{i}] 引用非法 requirement handle: {rh_str!r}"
                    ) from None
                if rh in seen_rh:
                    raise IssueHandleResolutionError(
                        f"Issue [{i}] 重复 requirement handle: {rh_str}"
                    )
                seen_rh.add(rh)
                if rh not in requirement_catalog_handles:
                    raise IssueHandleResolutionError(
                        f"Issue [{i}] 引用未知 requirement handle: {rh_str}"
                    )
                requirement_handles.append(rh)

            handled.append(
                HandledIssueCandidate(
                    handle=_make_handle(i + 1),
                    category=iss.category,
                    severity_hint=iss.severity_hint,
                    title=iss.title,
                    description=iss.description,
                    citation_handles=tuple(citation_handles),
                    requirement_handles=tuple(requirement_handles),
                )
            )

        return cls(
            candidates=tuple(handled),
            project_id=project_id,
            review_run_id=review_run_id,
            analysis_sufficient=True,
        )

    def __len__(self) -> int:
        return len(self.candidates)

    def resolve(self, handle: IssueHandle) -> HandledIssueCandidate:
        for c in self.candidates:
            if c.handle == handle:
                return c
        raise ValueError(f"未知 issue handle: {handle.value}")

    def resolve_handles(self, handles: list[IssueHandle]) -> tuple[HandledIssueCandidate, ...]:
        seen: set[IssueHandle] = set()
        result: list[HandledIssueCandidate] = []
        for h in handles:
            if h in seen:
                raise DuplicateIssueHandleError(f"重复 issue handle: {h.value}")
            seen.add(h)
            result.append(self.resolve(h))
        return tuple(result)
