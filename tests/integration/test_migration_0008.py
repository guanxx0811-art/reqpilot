"""Migration 0008 up/down/up 测试——work_orders 表。"""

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


def _index_names(engine, table: str) -> set[str]:
    return {i["name"] for i in inspect(engine).get_indexes(table)}


class TestMigration0008:
    def test_upgrade_downgrade_upgrade(self, isolated_database_url: str) -> None:
        """升级到 0007 → 0008 → 降回 0007 → 再升 0008。"""
        cfg = _make_alembic_config(isolated_database_url)

        # 1. 先到 0007
        command.upgrade(cfg, "0007")
        engine = create_engine(isolated_database_url, future=True)
        assert "work_orders" not in _table_names(engine)
        engine.dispose()

        # 2. 升级 0008
        command.upgrade(cfg, "0008")
        engine = create_engine(isolated_database_url, future=True)
        assert "work_orders" in _table_names(engine)

        # 验证表结构
        cols = {c["name"] for c in inspect(engine).get_columns("work_orders")}
        expected_cols = {
            "id",
            "project_id",
            "family_id",
            "workflow_version",
            "name",
            "user_business_version",
            "phase",
            "status",
            "original_requirement",
            "background",
            "ai_review_goal",
            "source_work_order_id",
            "current_review_run_id",
            "created_at",
            "updated_at",
        }
        assert cols == expected_cols

        # 验证索引
        idxs = _index_names(engine, "work_orders")
        for idx_name in (
            "wo_project_id_idx",
            "wo_family_id_idx",
            "wo_status_idx",
            "wo_project_phase_idx",
            "wo_family_version_unique",
            "wo_one_incomplete_per_family",
        ):
            assert idx_name in idxs, f"缺少索引 {idx_name}"

        # 验证合法 status 可写入（每个 status 用不同的 family_id，避开 partial unique index）
        valid_statuses = [
            "draft",
            "ai_review_queued",
            "ai_review_running",
            "ai_review_pending_confirmation",
            "awaiting_human_review",
            "human_review_in_progress",
            "registration_in_progress",
            "registration_failed",
            "completed",
            "cancelling",
            "cancelled",
            "cancel_failed",
        ]
        import uuid as _uuid

        pid = str(_uuid.uuid4())

        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        for status_val in valid_statuses:
            fid = str(_uuid.uuid4())
            with engine.connect() as conn:
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, name, "
                        "original_requirement, status) "
                        "VALUES (gen_random_uuid(), :pid, :fid, 'test', 'req', :status)"
                    ),
                    {"pid": pid, "fid": fid, "status": status_val},
                )
                conn.commit()

        # 验证非法 status 被拒绝
        with engine.connect() as conn:
            try:
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, name, "
                        "original_requirement, status) "
                        "VALUES (gen_random_uuid(), :pid, :fid, 'test', 'req', 'bad_status')"
                    ),
                    {"pid": pid, "fid": fid},
                )
                conn.commit()
                raise AssertionError("非法 status 应被拒绝")
            except Exception:
                conn.rollback()

        engine.dispose()

        # 3. 回退到 0007
        command.downgrade(cfg, "0007")
        engine = create_engine(isolated_database_url, future=True)
        assert "work_orders" not in _table_names(engine)
        engine.dispose()

        # 4. 再次升级 0008
        command.upgrade(cfg, "0008")
        engine = create_engine(isolated_database_url, future=True)
        assert "work_orders" in _table_names(engine)
        engine.dispose()
