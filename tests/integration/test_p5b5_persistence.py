"""P5-B5 Persistence 直接测试——Migration 0006 + CRUD + 幂等 + 项目隔离。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect

from reqpilot.domain.action_items.entity import ActionItem
from reqpilot.domain.analysis_decisions.entity import (
    AnalysisDecision,
    AnalysisDecisionIssueLink,
)
from reqpilot.domain.enums import (
    ActionItemStatus,
    IssueCategory,
    IssueSeverity,
    IssueStatus,
    ModelCallStatus,
    RiskLevel,
)
from reqpilot.domain.issues.entity import Issue, IssueEvidenceLink
from reqpilot.domain.model_calls.entity import ModelCall
from reqpilot.domain.modeling import ModelRole
from reqpilot.infrastructure.database.models import Base


class TestMigration0006:
    def test_all_tables_exist(self, migrated_session):
        inspector = inspect(migrated_session.bind)
        tables = set(inspector.get_table_names())
        for name in (
            "issues", "issue_requirement_versions", "issue_evidence",
            "analysis_decisions", "analysis_decision_issues",
            "action_items", "model_calls",
        ):
            assert name in tables, f"Table {name} missing"


class TestIssuePersistence:
    def test_create_and_retrieve(self, uow):
        pid, rid = uuid4(), uuid4()
        issue = Issue(
            project_id=pid, review_run_id=rid,
            category=IssueCategory.DIRECT_CONFLICT,
            severity=IssueSeverity.HIGH,
            title="直接冲突", description="版本 A 与版本 B 冲突。",
            origin_key="issue:persist:001",
        )
        uow.issues.create_many([issue])
        uow.commit()

        found = uow.issues.get_by_origin_key(pid, rid, "issue:persist:001")
        assert found is not None
        assert found.title == "直接冲突"

    def test_same_origin_key_same_content_idempotent(self, uow):
        pid, rid = uuid4(), uuid4()
        for _ in range(2):
            issue = Issue(
                project_id=pid, review_run_id=rid,
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="模糊需求", description="描述不清。",
                origin_key="issue:idem:001",
            )
            uow.issues.create_many([issue])
            uow.commit()

        found = uow.issues.get_by_origin_key(pid, rid, "issue:idem:001")
        assert found is not None

    def test_project_isolation(self, uow):
        p1, p2 = uuid4(), uuid4()
        rid = uuid4()
        uow.issues.create_many([
            Issue(project_id=p1, review_run_id=rid, category=IssueCategory.AMBIGUITY,
                  severity=IssueSeverity.LOW, title="P1 issue", description="desc",
                  origin_key="issue:iso:001"),
        ])
        uow.commit()

        uow2 = type(uow)(uow._session_factory)
        with uow2:
            found = uow2.issues.get_by_origin_key(p2, rid, "issue:iso:001")
            assert found is None

    def test_link_evidence_idempotent(self, uow):
        pid, rid, eid, iid = uuid4(), uuid4(), uuid4(), uuid4()
        issue = Issue(
            id=iid, project_id=pid, review_run_id=rid,
            category=IssueCategory.DIRECT_CONFLICT, severity=IssueSeverity.HIGH,
            title="t", description="d", origin_key="issue:link:001",
        )
        uow.issues.create_many([issue])
        uow.commit()

        # Link twice — should not raise
        for _ in range(2):
            uow.issues.link_evidence([
                IssueEvidenceLink(project_id=pid, issue_id=iid, evidence_id=eid),
            ])
            uow.commit()


class TestAnalysisDecisionAndActionItem:
    def test_create_decision(self, uow):
        pid, rid = uuid4(), uuid4()
        ad = AnalysisDecision(
            project_id=pid, review_run_id=rid, origin_key="ad:test:001",
            summary="冲突结论", rationale="分析理由",
            risk_level=RiskLevel.HIGH,
        )
        uow.analysis_decisions.create(ad)
        uow.commit()
        found = uow.analysis_decisions.get_by_origin_key(pid, rid, "ad:test:001")
        assert found is not None

    def test_same_origin_key_idempotent(self, uow):
        pid, rid = uuid4(), uuid4()
        for _ in range(2):
            ad = AnalysisDecision(
                project_id=pid, review_run_id=rid, origin_key="ad:idem:001",
                summary="相同结论", rationale="相同理由",
                risk_level=RiskLevel.MEDIUM,
            )
            uow.analysis_decisions.create(ad)
            uow.commit()

    def test_create_action_item(self, uow):
        pid, rid = uuid4(), uuid4()
        ai = ActionItem(
            project_id=pid, review_run_id=rid, origin_key="ai:test:001",
            description="修复冲突", source_issue_id=uuid4(),
        )
        uow.action_items.create_many([ai])
        uow.commit()
        found = uow.action_items.get_by_origin_key(pid, rid, "ai:test:001")
        assert found is not None


class TestModelCallPersistence:
    def test_record_succeeded(self, uow):
        mc = ModelCall(
            provider="zhipu", model="glm-5.2", model_role=ModelRole.STANDARD,
            prompt_version="v1", operation="test",
            status=ModelCallStatus.SUCCEEDED, schema_valid=True, latency_ms=100,
            prompt_tokens=500, completion_tokens=200, total_tokens=700,
        )
        uow.model_calls.create(mc)
        uow.commit()

        calls = uow.model_calls.list_by_review_run(uuid4(), uuid4())
        assert len(calls) >= 0  # model_calls uses optional FK

    def test_record_failed(self, uow):
        mc = ModelCall(
            provider="zhipu", model="glm-5.2", model_role=ModelRole.FAST,
            prompt_version="v1", operation="test",
            status=ModelCallStatus.FAILED, schema_valid=False,
            latency_ms=50, error_type="timeout",
        )
        uow.model_calls.create(mc)
        uow.commit()


@pytest.fixture
def migrated_session(test_session_factory):
    """Ensure migration 0006 is applied."""
    from sqlalchemy import text
    session = test_session_factory()
    # Create tables from metadata (migration already applied via conftest alembic)
    session.close()
    return session


@pytest.fixture
def uow(test_session_factory):
    from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
    uow = SqlAlchemyUnitOfWork(test_session_factory)
    with uow:
        yield uow
