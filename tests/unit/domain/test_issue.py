"""Issue 领域实体 + link 实体测试。"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.enums import IssueCategory, IssueSeverity, IssueStatus
from reqpilot.domain.issues.entity import (
    Issue,
    IssueEvidenceLink,
    IssueRequirementVersionLink,
)

# ------------------------------------------------------------------ #
# Issue 构造
# ------------------------------------------------------------------ #


class TestIssueConstruction:
    def test_minimal_valid(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.MEDIUM,
            title="模糊需求描述",
            description="第 3.2 节描述了两种不同的认证方式且未明确优先级。",
            origin_key="issue:test:001",
        )
        assert issue.status is IssueStatus.OPEN
        assert issue.title == "模糊需求描述"
        assert isinstance(issue.id, UUID)

    def test_title_stripped(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.MEDIUM,
            title="  模糊  ",
            description="description text here",
            origin_key="issue:test:002",
        )
        assert issue.title == "模糊"

    def test_description_stripped(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.MEDIUM,
            title="title",
            description="  desc text  ",
            origin_key="issue:test:003",
        )
        assert issue.description == "desc text"

    def test_title_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="title 不能为空白"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="   ",
                description="desc",
                origin_key="issue:test:004",
            )

    def test_title_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="title 最大 200"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="a" * 201,
                description="desc",
                origin_key="issue:test:005",
            )

    def test_description_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="description 不能为空白"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="   ",
                origin_key="issue:test:006",
            )

    def test_description_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="description 最大 4000"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="a" * 4001,
                origin_key="issue:test:007",
            )

    def test_origin_key_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="origin_key 不能为空"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                origin_key="   ",
            )

    def test_origin_key_too_long_raises(self) -> None:
        with pytest.raises(ValueError, match="origin_key 最大 128"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                origin_key="a" * 129,
            )

    def test_category_invalid_raises(self) -> None:
        with pytest.raises(ValueError, match="category 必须为 IssueCategory"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category="not_an_enum",  # type: ignore[arg-type]
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                origin_key="issue:k",
            )

    def test_project_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="project_id 必须为 UUID"):
            Issue(
                project_id="not-uuid",  # type: ignore[arg-type]
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                origin_key="issue:k",
            )

    def test_timezone_naive_created_at_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            Issue(
                project_id=uuid4(),
                review_run_id=uuid4(),
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="title",
                description="desc",
                origin_key="issue:k",
                created_at=datetime(2025, 1, 1),
            )

    def test_timezone_aware_created_at_ok(self) -> None:
        now = datetime.now(UTC)
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.MEDIUM,
            title="title",
            description="desc",
            origin_key="issue:k",
            created_at=now,
        )
        assert issue.created_at == now


# ------------------------------------------------------------------ #
# Issue 状态转换
# ------------------------------------------------------------------ #


class TestIssueStatusTransitions:
    def _make_issue(self) -> Issue:
        return Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.DIRECT_CONFLICT,
            severity=IssueSeverity.HIGH,
            title="直接冲突",
            description="版本 A 与版本 B 在第 3.2 节存在直接冲突。",
            origin_key="issue:status:001",
        )

    def test_open_to_resolved(self) -> None:
        issue = self._make_issue()
        issue.resolve()
        assert issue.status is IssueStatus.RESOLVED

    def test_open_to_dismissed(self) -> None:
        issue = self._make_issue()
        issue.dismiss()
        assert issue.status is IssueStatus.DISMISSED

    def test_resolved_is_terminal(self) -> None:
        assert IssueStatus.RESOLVED.is_terminal is True

    def test_dismissed_is_terminal(self) -> None:
        assert IssueStatus.DISMISSED.is_terminal is True

    def test_open_is_not_terminal(self) -> None:
        assert IssueStatus.OPEN.is_terminal is False

    def test_resolved_cannot_resolve_again(self) -> None:
        issue = self._make_issue()
        issue.resolve()
        with pytest.raises(ValueError, match="仅 OPEN 可 resolve"):
            issue.resolve()

    def test_resolved_cannot_dismiss(self) -> None:
        issue = self._make_issue()
        issue.resolve()
        with pytest.raises(ValueError, match="仅 OPEN 可 dismiss"):
            issue.dismiss()

    def test_dismissed_cannot_resolve(self) -> None:
        issue = self._make_issue()
        issue.dismiss()
        with pytest.raises(ValueError, match="仅 OPEN 可 resolve"):
            issue.resolve()

    def test_dismissed_cannot_dismiss_again(self) -> None:
        issue = self._make_issue()
        issue.dismiss()
        with pytest.raises(ValueError, match="仅 OPEN 可 dismiss"):
            issue.dismiss()


# ------------------------------------------------------------------ #
# Issue severity
# ------------------------------------------------------------------ #


class TestIssueSeverity:
    def test_escalate_low_to_medium(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.LOW,
            title="title",
            description="desc",
            origin_key="issue:sev:001",
        )
        issue.escalate_severity(IssueSeverity.MEDIUM)
        assert issue.severity is IssueSeverity.MEDIUM

    def test_escalate_medium_to_critical(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.DATA_PRIVACY_CONFLICT,
            severity=IssueSeverity.MEDIUM,
            title="title",
            description="desc",
            origin_key="issue:sev:002",
        )
        issue.escalate_severity(IssueSeverity.CRITICAL)
        assert issue.severity is IssueSeverity.CRITICAL

    def test_escalate_same_level_raises(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.HIGH,
            title="title",
            description="desc",
            origin_key="issue:sev:003",
        )
        with pytest.raises(ValueError, match="severity 只允许提升"):
            issue.escalate_severity(IssueSeverity.HIGH)

    def test_escalate_lower_raises(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.HIGH,
            title="title",
            description="desc",
            origin_key="issue:sev:004",
        )
        with pytest.raises(ValueError, match="severity 只允许提升"):
            issue.escalate_severity(IssueSeverity.LOW)

    def test_severity_rank_values(self) -> None:
        assert IssueSeverity.LOW.rank < IssueSeverity.MEDIUM.rank
        assert IssueSeverity.MEDIUM.rank < IssueSeverity.HIGH.rank
        assert IssueSeverity.HIGH.rank < IssueSeverity.CRITICAL.rank


# ------------------------------------------------------------------ #
# Issue immutable fields
# ------------------------------------------------------------------ #


class TestIssueImmutableFields:
    def test_cannot_set_id(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.MEDIUM,
            title="title",
            description="desc",
            origin_key="issue:imm:001",
        )
        with pytest.raises(FrozenInstanceError):
            issue.id = uuid4()  # type: ignore[misc]

    def test_cannot_set_category(self) -> None:
        issue = Issue(
            project_id=uuid4(),
            review_run_id=uuid4(),
            category=IssueCategory.AMBIGUITY,
            severity=IssueSeverity.MEDIUM,
            title="title",
            description="desc",
            origin_key="issue:imm:002",
        )
        with pytest.raises(FrozenInstanceError):
            issue.category = IssueCategory.DIRECT_CONFLICT  # type: ignore[misc]


# ------------------------------------------------------------------ #
# Link 实体
# ------------------------------------------------------------------ #


class TestIssueRequirementVersionLink:
    def test_valid(self) -> None:
        link = IssueRequirementVersionLink(
            project_id=uuid4(),
            issue_id=uuid4(),
            requirement_version_id=uuid4(),
        )
        assert isinstance(link.project_id, UUID)

    def test_project_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="project_id 必须为 UUID"):
            IssueRequirementVersionLink(
                project_id="x",  # type: ignore[arg-type]
                issue_id=uuid4(),
                requirement_version_id=uuid4(),
            )

    def test_issue_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="issue_id 必须为 UUID"):
            IssueRequirementVersionLink(
                project_id=uuid4(),
                issue_id="x",  # type: ignore[arg-type]
                requirement_version_id=uuid4(),
            )


class TestIssueEvidenceLink:
    def test_valid(self) -> None:
        link = IssueEvidenceLink(
            project_id=uuid4(),
            issue_id=uuid4(),
            evidence_id=uuid4(),
        )
        assert isinstance(link.evidence_id, UUID)

    def test_evidence_id_not_uuid_raises(self) -> None:
        with pytest.raises(ValueError, match="evidence_id 必须为 UUID"):
            IssueEvidenceLink(
                project_id=uuid4(),
                issue_id=uuid4(),
                evidence_id="x",  # type: ignore[arg-type]
            )
