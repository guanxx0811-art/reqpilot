"""Migration 0020 测试——清理 drift 唯一约束 word_submission_unique。"""

from __future__ import annotations

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect, text

from alembic import command


def _make_alembic_config(url: str) -> AlembicConfig:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _unique_constraint_names(engine, table: str) -> set[str]:
    return {uc["name"] for uc in inspect(engine).get_unique_constraints(table)}


class TestMigration0020:
    def test_clean_db_upgrade_preserves_canonical_constraints(
        self, isolated_database_url: str
    ) -> None:
        """SCENARIO B：clean DB 无 drift 约束 → upgrade head 不报错，canonical 约束不变。"""
        cfg = _make_alembic_config(isolated_database_url)
        command.upgrade(cfg, "head")
        engine = create_engine(isolated_database_url, future=True)
        try:
            uniq = _unique_constraint_names(engine, "work_order_review_decisions")
            assert "word_submission_unique" not in uniq
            assert "word_one_decision_per_candidate" in uniq
        finally:
            engine.dispose()

    def test_drift_constraint_dropped_on_upgrade(self, isolated_database_url: str) -> None:
        """SCENARIO A：drift DB 存在 word_submission_unique → upgrade head 后约束被清除。"""
        cfg = _make_alembic_config(isolated_database_url)

        # 升级到 0019（0020 之前），手工注入 drift 约束，模拟 UAT drift 状态
        command.upgrade(cfg, "0019")
        engine = create_engine(isolated_database_url, future=True)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE work_order_review_decisions "
                        "ADD CONSTRAINT word_submission_unique "
                        "UNIQUE (project_id, work_order_id, submission_id)"
                    )
                )
            assert "word_submission_unique" in _unique_constraint_names(
                engine, "work_order_review_decisions"
            )
        finally:
            engine.dispose()

        # 升级 0020（head）→ drift 约束被 drop，canonical 约束保留
        command.upgrade(cfg, "head")
        engine = create_engine(isolated_database_url, future=True)
        try:
            uniq = _unique_constraint_names(engine, "work_order_review_decisions")
            assert "word_submission_unique" not in uniq
            assert "word_one_decision_per_candidate" in uniq
        finally:
            engine.dispose()

    def test_downgrade_does_not_restore_drift_constraint(self, isolated_database_url: str) -> None:
        """downgrade 为 no-op：不回恢复已 drop 的 drift 约束，canonical 约束保留。"""
        cfg = _make_alembic_config(isolated_database_url)

        command.upgrade(cfg, "0019")
        engine = create_engine(isolated_database_url, future=True)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE work_order_review_decisions "
                        "ADD CONSTRAINT word_submission_unique "
                        "UNIQUE (project_id, work_order_id, submission_id)"
                    )
                )
        finally:
            engine.dispose()

        command.upgrade(cfg, "head")  # 0020 清除 drift 约束
        command.downgrade(cfg, "0019")  # no-op：不恢复 drift 约束

        engine = create_engine(isolated_database_url, future=True)
        try:
            uniq = _unique_constraint_names(engine, "work_order_review_decisions")
            assert "word_submission_unique" not in uniq
            assert "word_one_decision_per_candidate" in uniq
        finally:
            engine.dispose()
