"""Migration 0003 up/down/up 测试。"""

from __future__ import annotations

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect, text

from alembic import command


def _make_alembic_config(url: str) -> AlembicConfig:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _table_names(engine) -> set[str]:
    inspector = inspect(engine)
    return set(inspector.get_table_names())


class TestMigration0003:
    def test_upgrade_downgrade_upgrade(self, isolated_database_url: str) -> None:
        # 1. 先 upgrade 到 0002
        cfg = _make_alembic_config(isolated_database_url)
        command.upgrade(cfg, "0002")
        engine = create_engine(isolated_database_url, future=True)

        base_tables = {
            "projects",
            "documents",
            "document_versions",
            "document_chunks",
            "alembic_version",
        }
        assert _table_names(engine) >= base_tables

        # 2. upgrade 到 0003
        command.upgrade(cfg, "0003")
        phase5_tables = {
            "review_runs",
            "review_run_sources",
            "requirements",
            "requirement_versions",
            "evidence",
            "requirement_version_evidence",
        }
        all_tables = _table_names(engine)
        assert phase5_tables <= all_tables
        assert base_tables <= all_tables

        # 验证 CHECK 约束
        inspector = inspect(engine)
        self._assert_constraints(inspector)

        # 3. downgrade 到 0002
        command.downgrade(cfg, "0002")
        after_downgrade = _table_names(engine)
        assert phase5_tables & after_downgrade == set()
        assert base_tables <= after_downgrade

        # 4. 再次 upgrade 到 0003
        command.upgrade(cfg, "0003")
        after_reup = _table_names(engine)
        assert phase5_tables <= after_reup

        engine.dispose()

    def test_phase1_phase2_data_preserved(self, isolated_database_url: str) -> None:
        """downgrade 0003 后 0001/0002 表和数据保持完好。"""
        cfg = _make_alembic_config(isolated_database_url)
        command.upgrade(cfg, "0003")

        engine = create_engine(isolated_database_url, future=True)
        # 往 projects 插入测试数据
        import uuid

        pid = uuid.uuid4()
        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO projects (id, name) VALUES (:id, :name)"),
                {"id": pid, "name": "test_project"},
            )
            conn.commit()

        # downgrade
        command.downgrade(cfg, "0002")

        # 验证 projects 数据仍在
        with engine.connect() as conn:
            result = conn.execute(text("SELECT id, name FROM projects WHERE id = :id"), {"id": pid})
            row = result.fetchone()
            assert row is not None
            assert row[1] == "test_project"

        engine.dispose()

    @staticmethod
    def _assert_constraints(inspector) -> None:
        """验证关键 CHECK 约束存在。"""
        # review_runs status check + lease checks
        rr_checks = {c["name"] for c in inspector.get_check_constraints("review_runs")}
        assert "review_runs_status_check" in rr_checks
        assert "review_runs_lease_coherence_check" in rr_checks
        assert "review_runs_lease_status_check" in rr_checks
        assert "review_runs_completed_at_check" in rr_checks
        assert "review_runs_error_status_check" in rr_checks
        assert "review_runs_error_code_length_check" in rr_checks
        assert "review_runs_error_message_length_check" in rr_checks

        # requirements status check + origin_key unique
        req_checks = {c["name"] for c in inspector.get_check_constraints("requirements")}
        assert "requirements_status_check" in req_checks
        assert "requirements_current_version_check" in req_checks

        # 部分唯一索引检查
        req_indexes = {idx["name"] for idx in inspector.get_indexes("requirements")}
        assert "requirements_origin_key_non_null_unique" in req_indexes
        assert "requirements_origin_key_null_unique" in req_indexes

        # requirement_versions
        rv_checks = {c["name"] for c in inspector.get_check_constraints("requirement_versions")}
        assert "requirement_versions_type_check" in rv_checks
        assert "requirement_versions_risk_level_check" in rv_checks
        assert "requirement_versions_confidence_check" in rv_checks

        # evidence
        ev_uniques = {c["name"] for c in inspector.get_unique_constraints("evidence")}
        assert "evidence_review_run_chunk_unique" in ev_uniques

        # FK 存在
        rr_fks = {fk["name"] for fk in inspector.get_foreign_keys("review_runs")}
        assert "review_runs_project_id_fkey" in rr_fks

        rve_fks = {fk["name"] for fk in inspector.get_foreign_keys("requirement_version_evidence")}
        assert "rve_project_requirement_version_fkey" in rve_fks
        assert "rve_project_evidence_fkey" in rve_fks
