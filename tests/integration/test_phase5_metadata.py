"""Phase 5 ORM metadata 与 Migration 一致性测试。

关键 ORM metadata 约束与 Migration 0003 已验证一致。
"""

from __future__ import annotations

from alembic.config import Config as AlembicConfig
from sqlalchemy import ForeignKeyConstraint, create_engine

from alembic import command
from reqpilot.infrastructure.database.models import Base


class TestMetadataConsistency:
    def test_requirement_versions_project_id_id_unique(self) -> None:
        table = Base.metadata.tables["requirement_versions"]
        constraints = {c.name for c in table.constraints if hasattr(c, "name")}
        assert "requirement_versions_project_id_id_unique" in constraints

    def test_evidence_project_id_id_unique(self) -> None:
        table = Base.metadata.tables["evidence"]
        constraints = {c.name for c in table.constraints if hasattr(c, "name")}
        assert "evidence_project_id_id_unique" in constraints

    def test_rve_fk_constraint_names(self) -> None:
        """RVE 的两个复合 FK constraint name 可解析。"""
        table = Base.metadata.tables["requirement_version_evidence"]
        fks = {c.name for c in table.constraints if isinstance(c, ForeignKeyConstraint)}
        assert "rve_project_requirement_version_fkey" in fks
        assert "rve_project_evidence_fkey" in fks

    def test_rve_fk_local_columns_and_remote(self) -> None:
        """RVE 复合 FK 的本地列和远端表/列验证。"""
        table = Base.metadata.tables["requirement_version_evidence"]
        fks: dict[str, ForeignKeyConstraint] = {}
        for c in table.constraints:
            if isinstance(c, ForeignKeyConstraint):
                fks[c.name] = c

        rv_fk = fks["rve_project_requirement_version_fkey"]
        assert list(rv_fk.columns) == [
            table.c.project_id,
            table.c.requirement_version_id,
        ]
        assert len(rv_fk.elements) == 2
        assert rv_fk.elements[0].column.table.name == "requirement_versions"
        assert rv_fk.elements[0].column.key == "project_id"
        assert rv_fk.elements[1].column.table.name == "requirement_versions"
        assert rv_fk.elements[1].column.key == "id"

        ev_fk = fks["rve_project_evidence_fkey"]
        assert list(ev_fk.columns) == [
            table.c.project_id,
            table.c.evidence_id,
        ]
        assert len(ev_fk.elements) == 2
        assert ev_fk.elements[0].column.table.name == "evidence"
        assert ev_fk.elements[0].column.key == "project_id"
        assert ev_fk.elements[1].column.table.name == "evidence"
        assert ev_fk.elements[1].column.key == "id"

    def test_create_all_on_empty_schema(self, isolated_database_url: str) -> None:
        """drop_all 后的空 schema 中 create_all 成功。"""
        engine = create_engine(isolated_database_url, future=True)
        try:
            Base.metadata.create_all(engine)
            Base.metadata.drop_all(engine)
            # 空 schema 上 create_all
            Base.metadata.create_all(engine)
            Base.metadata.drop_all(engine)
        finally:
            engine.dispose()

    def test_create_all_idempotent_after_migration(self, isolated_database_url: str) -> None:
        """migration head 后 create_all(checkfirst=True) 幂等。"""
        cfg = AlembicConfig("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", isolated_database_url)
        command.upgrade(cfg, "head")
        engine = create_engine(isolated_database_url, future=True)
        try:
            Base.metadata.create_all(engine, checkfirst=True)
        finally:
            engine.dispose()
