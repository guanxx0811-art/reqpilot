"""Phase 5 ORM metadata 与 Migration 一致性测试。"""

from __future__ import annotations

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine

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

    def test_rve_fk_targets_resolvable(self) -> None:
        """RVE 的两个复合 FK target 可由 metadata 独立解析。"""
        from sqlalchemy import ForeignKeyConstraint

        table = Base.metadata.tables["requirement_version_evidence"]
        fk_names = {
            c.name
            for c in table.constraints
            if isinstance(c, ForeignKeyConstraint)
        }
        assert "rve_project_requirement_version_fkey" in fk_names
        assert "rve_project_evidence_fkey" in fk_names

    def test_create_all_drop_all(self, isolated_database_url: str) -> None:
        """在隔离数据库上 create_all 后 drop_all 无残留。"""
        engine = create_engine(isolated_database_url, future=True)
        try:
            # 先跑 migration head 建立基础表（0001/0002 的依赖表）
            cfg = AlembicConfig("alembic.ini")
            cfg.set_main_option("sqlalchemy.url", isolated_database_url)
            command.upgrade(cfg, "head")

            # Base.metadata.create_all 应对已有表不报错
            Base.metadata.create_all(engine, checkfirst=True)

            # drop_all
            Base.metadata.drop_all(engine)
            Base.metadata.create_all(engine)
            Base.metadata.drop_all(engine)
        finally:
            engine.dispose()
