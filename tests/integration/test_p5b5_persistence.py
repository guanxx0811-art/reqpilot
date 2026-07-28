"""P5-B5 Persistence 直接测试——Migration 0006 + CRUD + 幂等 + 项目隔离。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import inspect, text

from reqpilot.domain.action_items.entity import ActionItem
from reqpilot.domain.analysis_decisions.entity import AnalysisDecision
from reqpilot.domain.enums import (
    IssueCategory,
    IssueSeverity,
    ModelCallStatus,
    RiskLevel,
)
from reqpilot.domain.issues.entity import Issue
from reqpilot.domain.model_calls.entity import ModelCall
from reqpilot.domain.modeling import ModelRole


def _ensure_project(conn, pid):
    conn.execute(
        text(
            "INSERT INTO projects (id, name, status, created_at, updated_at) "
            "VALUES (:id, 'test', 'active', :now, :now) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        {"id": pid, "now": datetime.now(UTC)},
    )
    conn.commit()


def _ensure_review_run(conn, pid, rid):
    conn.execute(
        text(
            "INSERT INTO review_runs (id, project_id, status, created_at, updated_at) "
            "VALUES (:id, :pid, 'pending', :now, :now) "
            "ON CONFLICT (project_id, id) DO NOTHING"
        ),
        {"id": rid, "pid": pid, "now": datetime.now(UTC)},
    )
    conn.commit()


def _setup_fks(uow, pid, rid):
    _ensure_project(uow._session, pid)
    _ensure_review_run(uow._session, pid, rid)


class TestMigration0006:
    def test_all_tables_exist(self, db_connection):
        inspector = inspect(db_connection)
        tables = set(inspector.get_table_names())
        for name in (
            "issues",
            "issue_requirement_versions",
            "issue_evidence",
            "analysis_decisions",
            "analysis_decision_issues",
            "action_items",
            "model_calls",
        ):
            assert name in tables, f"Table {name} missing"


class TestIssuePersistence:
    def test_create_and_retrieve(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow, pid, rid)
            issue = Issue(
                project_id=pid,
                review_run_id=rid,
                category=IssueCategory.DIRECT_CONFLICT,
                severity=IssueSeverity.HIGH,
                title="直接冲突",
                description="版本 A 与版本 B 冲突。",
                origin_key="issue:persist:001",
            )
            uow.issues.create_many([issue])
            uow.commit()

        with uow_factory() as uow:
            found = uow.issues.get_by_origin_key(pid, rid, "issue:persist:001")
            assert found is not None
            assert found.title == "直接冲突"

    def test_same_origin_key_idempotent(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow, pid, rid)
            issue = Issue(
                project_id=pid,
                review_run_id=rid,
                category=IssueCategory.AMBIGUITY,
                severity=IssueSeverity.MEDIUM,
                title="模糊需求",
                description="描述不清。",
                origin_key="issue:idem:001",
            )
            uow.issues.create_many([issue])
            # same origin_key second time — ON CONFLICT DO NOTHING, no error
            uow.issues.create_many([issue])
            uow.commit()

    def test_project_isolation(self, uow_factory):
        p1, p2 = uuid4(), uuid4()
        rid = uuid4()
        with uow_factory() as uow:
            _setup_fks(uow, p1, rid)
            uow.issues.create_many(
                [
                    Issue(
                        project_id=p1,
                        review_run_id=rid,
                        category=IssueCategory.AMBIGUITY,
                        severity=IssueSeverity.LOW,
                        title="P1 issue",
                        description="desc",
                        origin_key="issue:iso:001",
                    ),
                ]
            )
            uow.commit()

        with uow_factory() as uow:
            found = uow.issues.get_by_origin_key(p2, rid, "issue:iso:001")
            assert found is None


class TestAnalysisDecisionAndActionItem:
    def test_create_decision(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow, pid, rid)
            ad = AnalysisDecision(
                project_id=pid,
                review_run_id=rid,
                origin_key="ad:test:001",
                summary="冲突结论",
                rationale="分析理由",
                risk_level=RiskLevel.HIGH,
            )
            uow.analysis_decisions.create(ad)
            uow.commit()

        with uow_factory() as uow:
            found = uow.analysis_decisions.get_by_origin_key(pid, rid, "ad:test:001")
            assert found is not None

    def test_same_origin_key_idempotent(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow, pid, rid)
            ad = AnalysisDecision(
                project_id=pid,
                review_run_id=rid,
                origin_key="ad:idem:001",
                summary="相同结论",
                rationale="相同理由",
                risk_level=RiskLevel.MEDIUM,
            )
            uow.analysis_decisions.create(ad)
            # same origin_key twice — ON CONFLICT DO NOTHING
            uow.analysis_decisions.create(ad)
            uow.commit()

    def test_create_action_item_with_decision_source(self, uow_factory):
        pid, rid = uuid4(), uuid4()
        with uow_factory() as uow:
            _setup_fks(uow, pid, rid)
            # 先创建 AD 以满 FK
            ad = AnalysisDecision(
                project_id=pid,
                review_run_id=rid,
                origin_key="ad:ai_src:001",
                summary="s",
                rationale="r",
                risk_level=RiskLevel.LOW,
            )
            uow.analysis_decisions.create(ad)
            uow.commit()

        with uow_factory() as uow:
            ai = ActionItem(
                project_id=pid,
                review_run_id=rid,
                origin_key="ai:test:001",
                description="修复冲突",
                source_analysis_decision_id=ad.id,
            )
            uow.action_items.create_many([ai])
            uow.commit()

        with uow_factory() as uow:
            found = uow.action_items.get_by_origin_key(pid, rid, "ai:test:001")
            assert found is not None


class TestModelCallPersistence:
    def test_record_succeeded(self, uow_factory):
        with uow_factory() as uow:
            mc = ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="test",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
                prompt_tokens=500,
                completion_tokens=200,
                total_tokens=700,
            )
            uow.model_calls.create(mc)
            uow.commit()

    def test_record_failed(self, uow_factory):
        with uow_factory() as uow:
            mc = ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.FAST,
                prompt_version="v1",
                operation="test",
                status=ModelCallStatus.FAILED,
                schema_valid=False,
                latency_ms=50,
                error_type="timeout",
            )
            uow.model_calls.create(mc)
            uow.commit()

    def test_success_and_failure_both(self, uow_factory):
        with uow_factory() as uow:
            mc_ok = ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.FAST,
                prompt_version="v1",
                operation="test_both",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=50,
            )
            uow.model_calls.create(mc_ok)
            mc_fail = ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.FAST,
                prompt_version="v1",
                operation="test_both",
                status=ModelCallStatus.FAILED,
                schema_valid=False,
                latency_ms=0,
                error_type="test_error",
            )
            uow.model_calls.create(mc_fail)
            uow.commit()
