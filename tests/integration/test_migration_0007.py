"""Migration 0007 up/down/up 测试——goal, tags 列 + status 四值约束。"""

from __future__ import annotations

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect, text

from alembic import command


def _make_alembic_config(url: str) -> AlembicConfig:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _table_names(engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def _column_names(engine, table: str) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns(table)}


class TestMigration0007:
    def test_upgrade_downgrade_upgrade(self, isolated_database_url: str) -> None:
        """升级到 0006 → 0007 → 降回 0006 → 再升 0007。"""
        cfg = _make_alembic_config(isolated_database_url)

        # 1. 先到 0006
        command.upgrade(cfg, "0006")
        engine = create_engine(isolated_database_url, future=True)
        assert "projects" in _table_names(engine)
        cols_0006 = _column_names(engine, "projects")
        assert "goal" not in cols_0006
        assert "tags" not in cols_0006
        engine.dispose()

        # 2. 升级 0007
        command.upgrade(cfg, "0007")
        engine = create_engine(isolated_database_url, future=True)
        cols_0007 = _column_names(engine, "projects")
        assert "goal" in cols_0007
        assert "tags" in cols_0007

        # 验证四值 status 可写入
        with engine.connect() as conn:
            for status_val in ("planning", "active", "completed", "archived"):
                conn.execute(
                    text(
                        "INSERT INTO projects (id, name, status) "
                        "VALUES (gen_random_uuid(), :name, :status)"
                    ),
                    {"name": f"test_{status_val}", "status": status_val},
                )
                conn.commit()
            # 非法 status 被拒绝
            try:
                conn.execute(
                    text(
                        "INSERT INTO projects (id, name, status) "
                        "VALUES (gen_random_uuid(), 'bad', 'deleted')"
                    )
                )
                conn.commit()
                raise AssertionError("非法 status 'deleted' 应该被拒绝")
            except Exception:
                conn.rollback()

        # 验证 tags 默认 []
        with engine.connect() as conn:
            result = conn.execute(
                text(
                    "INSERT INTO projects (id, name) "
                    "VALUES (gen_random_uuid(), 'no_tags') RETURNING tags"
                )
            )
            row = result.fetchone()
            assert row is not None
            assert row[0] == []  # JSONB 默认空数组
            conn.commit()

        engine.dispose()

        # 3. 降级回 0006
        command.downgrade(cfg, "0006")
        engine = create_engine(isolated_database_url, future=True)
        cols_downgraded = _column_names(engine, "projects")
        assert "goal" not in cols_downgraded
        assert "tags" not in cols_downgraded

        # 验证 planning/completed 已回填
        with engine.connect() as conn:
            result = conn.execute(text("SELECT name, status FROM projects ORDER BY name"))
            rows = {(r[0], r[1]) for r in result}
            assert ("test_planning", "active") in rows  # planning → active
            assert ("test_completed", "archived") in rows  # completed → archived
            assert ("test_active", "active") in rows
            assert ("test_archived", "archived") in rows
        engine.dispose()

        # 4. 再次升级到 0007
        command.upgrade(cfg, "0007")
        engine = create_engine(isolated_database_url, future=True)
        assert "goal" in _column_names(engine, "projects")
        assert "tags" in _column_names(engine, "projects")
        engine.dispose()
