"""ReportCatalog——跨 Catalog handle 验证。I1 遗留项。

验证 ReviewReportOutput 中的 Issue/Evidence handle 全部存在且合法。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from reqpilot.application.ai.citation_mapping import CitationCatalog, CitationHandle
from reqpilot.application.ai.errors import (
    IssueHandleResolutionError,
)
from reqpilot.application.ai.issue_catalog import (
    IssueCandidateCatalog,
    IssueHandle,
)
from reqpilot.application.ai.schemas import (
    ReviewReportOutput,
)


@dataclass(frozen=True, slots=True)
class ValidatedReport:
    decision_summary: str
    decision_rationale: str
    decision_recommendation: str | None
    decision_issue_handles: tuple[IssueHandle, ...]
    decision_citation_handles: tuple[CitationHandle, ...]
    action_items: tuple[ValidatedActionItem, ...]

    def __post_init__(self) -> None:
        for ih in self.decision_issue_handles:
            if not isinstance(ih, IssueHandle):
                raise ValueError("decision_issue_handles 每项必须为 IssueHandle")
        for ch in self.decision_citation_handles:
            if not isinstance(ch, CitationHandle):
                raise ValueError("decision_citation_handles 每项必须为 CitationHandle")


@dataclass(frozen=True, slots=True)
class ValidatedActionItem:
    description: str
    source_issue_handles: tuple[IssueHandle, ...]

    def fingerprint(self) -> str:
        payload = {
            "description": self.description.strip().casefold(),
            "source_issue_handles": sorted(str(h) for h in self.source_issue_handles),
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_report_output(
    output: ReviewReportOutput,
    *,
    issue_catalog: IssueCandidateCatalog,
    citation_catalog: CitationCatalog,
) -> ValidatedReport:
    """验证 ReviewReportOutput 中所有 handle 存在性并返回已验证结果。

    - 未知 Issue/Evidence handle → IssueHandleResolutionError。
    - 重复 ActionItem fingerprint → IssueHandleResolutionError。
    - 不返回任何 Evidence 文本全文或 UUID。
    """
    if not issue_catalog.analysis_sufficient:
        raise IssueHandleResolutionError("issue_catalog 为 insufficient，无法生成报告")

    # 验证 decision issue_handles
    decision_issue_handles: list[IssueHandle] = []
    seen_ih: set[IssueHandle] = set()
    for ih_str in output.decision.issue_handles:
        try:
            ih = IssueHandle(ih_str)
        except Exception:
            raise IssueHandleResolutionError(
                f"decision 引用非法 issue handle: {ih_str!r}"
            ) from None
        if ih in seen_ih:
            raise IssueHandleResolutionError(f"decision 重复 issue handle: {ih_str}")
        seen_ih.add(ih)
        try:
            issue_catalog.resolve(ih)
        except ValueError:
            raise IssueHandleResolutionError(f"decision 引用未知 issue handle: {ih_str}") from None
        decision_issue_handles.append(ih)

    # 验证 decision citation_ids
    decision_citation_handles: list[CitationHandle] = []
    seen_ch: set[CitationHandle] = set()
    for cid in output.decision.citation_ids:
        try:
            ch = CitationHandle(cid)
        except Exception:
            raise IssueHandleResolutionError(
                f"decision 引用非法 citation handle: {cid!r}"
            ) from None
        if ch in seen_ch:
            raise IssueHandleResolutionError(f"decision 重复 citation handle: {cid}")
        seen_ch.add(ch)
        try:
            citation_catalog.resolve(ch)
        except Exception:
            raise IssueHandleResolutionError(f"decision 引用未知 citation handle: {cid}") from None
        decision_citation_handles.append(ch)

    # 验证 action items
    valid_items: list[ValidatedActionItem] = []
    seen_fps: set[str] = set()
    for ai in output.action_items:
        source_handles: list[IssueHandle] = []
        seen_src: set[IssueHandle] = set()
        for ih_str in ai.source_issue_handles:
            try:
                ih = IssueHandle(ih_str)
            except Exception:
                raise IssueHandleResolutionError(
                    f"action_item 引用非法 issue handle: {ih_str!r}"
                ) from None
            if ih in seen_src:
                raise IssueHandleResolutionError(f"action_item 重复 issue handle: {ih_str}")
            seen_src.add(ih)
            try:
                issue_catalog.resolve(ih)
            except ValueError:
                raise IssueHandleResolutionError(
                    f"action_item 引用未知 issue handle: {ih_str}"
                ) from None
            source_handles.append(ih)

        vitem = ValidatedActionItem(
            description=ai.description,
            source_issue_handles=tuple(source_handles),
        )
        fp = vitem.fingerprint()
        if fp in seen_fps:
            raise IssueHandleResolutionError(
                f"重复 ActionItem: description={ai.description[:80]!r}"
            )
        seen_fps.add(fp)
        valid_items.append(vitem)

    return ValidatedReport(
        decision_summary=output.decision.summary,
        decision_rationale=output.decision.rationale,
        decision_recommendation=output.decision.recommendation,
        decision_issue_handles=tuple(decision_issue_handles),
        decision_citation_handles=tuple(decision_citation_handles),
        action_items=tuple(valid_items),
    )
