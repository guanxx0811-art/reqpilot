"""Phase 8 IssueRepository 新增查询方法测试。"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import UUID

from reqpilot.domain.enums import IssueCategory, IssueSeverity, IssueStatus
from reqpilot.infrastructure.database.models.issue import IssueRecord
from reqpilot.infrastructure.database.repositories.issue_repository import (
    SqlAlchemyIssueRepository,
)

PID = UUID("00000000-0000-0000-0000-000000000001")
REQ_ID = UUID("00000000-0000-0000-0000-0000000000a1")
ISS_ID = UUID("00000000-0000-0000-0000-0000000000c1")
RUN_ID = UUID("00000000-0000-0000-0000-0000000000d1")
NOW = datetime.now(UTC)


class TestListByRequirementId:
    def test_returns_issues_for_requirement(self):
        session = MagicMock()
        mock_issue = IssueRecord(
            id=ISS_ID,
            project_id=PID,
            review_run_id=RUN_ID,
            category=IssueCategory.AMBIGUITY.value,
            severity=IssueSeverity.MEDIUM.value,
            status=IssueStatus.OPEN.value,
            title="歧义需求",
            description="描述不清",
            origin_key="ISS-001",
            created_at=NOW,
            updated_at=NOW,
        )
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_issue]
        session.execute.return_value = mock_result

        repo = SqlAlchemyIssueRepository(session)
        issues = repo.list_by_requirement_id(PID, REQ_ID)
        assert len(issues) == 1
        assert issues[0].id == ISS_ID
        assert issues[0].title == "歧义需求"
        assert issues[0].category == IssueCategory.AMBIGUITY

    def test_returns_empty_when_no_issues(self):
        session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        session.execute.return_value = mock_result

        repo = SqlAlchemyIssueRepository(session)
        issues = repo.list_by_requirement_id(PID, REQ_ID)
        assert issues == []
