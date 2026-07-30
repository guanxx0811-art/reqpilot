"""WorkOrder 数据库约束集成测试——FK、UNIQUE、partial unique index。"""

from __future__ import annotations

import uuid as _uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def engine(isolated_database_url: str):
    """在 0007 之上手动创建 work_orders 表（测试用），覆盖 upgrade 未执行的场景。"""
    from alembic.config import Config as AlembicConfig

    from alembic import command

    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", isolated_database_url)
    command.upgrade(cfg, "0008")

    eng = create_engine(isolated_database_url, future=True)
    yield eng
    eng.dispose()


class TestFamilyVersionUnique:
    """族内版本号唯一约束——wo_family_version_unique。"""

    def test_same_family_same_version_conflict(self, engine) -> None:
        pid = str(_uuid.uuid4())
        fid = str(_uuid.uuid4())

        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        # 第一条成功
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                    "name, original_requirement) "
                    "VALUES (gen_random_uuid(), :pid, :fid, 1, 'test', 'req')"
                ),
                {"pid": pid, "fid": fid},
            )
            conn.commit()

        # 第二条，同 family_id + workflow_version → 冲突
        with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                        "name, original_requirement) "
                        "VALUES (gen_random_uuid(), :pid, :fid, 1, 'test', 'req')"
                    ),
                    {"pid": pid, "fid": fid},
                )
                conn.commit()

    def test_same_family_different_version_ok(self, engine) -> None:
        pid = str(_uuid.uuid4())
        fid = str(_uuid.uuid4())

        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        # 用 completed 终态避免 partial unique index 冲突
        for v in (1, 2):
            with engine.connect() as conn:
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                        "name, original_requirement, status) "
                        "VALUES (gen_random_uuid(), :pid, :fid, :v, 'test', 'req', 'completed')"
                    ),
                    {"pid": pid, "fid": fid, "v": v},
                )
                conn.commit()
        # V3 用 draft（未完成状态，族内只有一个是允许的）
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                    "name, original_requirement, status) "
                    "VALUES (gen_random_uuid(), :pid, :fid, :v, 'test', 'req', 'draft')"
                ),
                {"pid": pid, "fid": fid, "v": 3},
            )
            conn.commit()


class TestOneIncompletePerFamily:
    """同一版本族最多一个未完成版本——wo_one_incomplete_per_family。"""

    def test_two_incomplete_in_same_family_conflict(self, engine) -> None:
        pid = str(_uuid.uuid4())
        fid = str(_uuid.uuid4())

        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        # 第一条 draft（未完成）
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                    "name, original_requirement, status) "
                    "VALUES (gen_random_uuid(), :pid, :fid, 1, 'test', 'req', 'draft')"
                ),
                {"pid": pid, "fid": fid},
            )
            conn.commit()

        # 第二条 draft（未完成）——同 family_id，应冲突
        with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                        "name, original_requirement, status) "
                        "VALUES (gen_random_uuid(), :pid, :fid, 2, 'test2', 'req2', "
                        "'awaiting_human_review')"
                    ),
                    {"pid": pid, "fid": fid},
                )
                conn.commit()

    def test_one_completed_one_incomplete_ok(self, engine) -> None:
        pid = str(_uuid.uuid4())
        fid = str(_uuid.uuid4())

        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        # 第一条 completed（终态）
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                    "name, original_requirement, status) "
                    "VALUES (gen_random_uuid(), :pid, :fid, 1, 'test', 'req', 'completed')"
                ),
                {"pid": pid, "fid": fid},
            )
            conn.commit()

        # 第二条 draft（未完成）——终态不参与 partial unique，应成功
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                    "name, original_requirement, status) "
                    "VALUES (gen_random_uuid(), :pid, :fid, 2, 'test2', 'req2', 'draft')"
                ),
                {"pid": pid, "fid": fid},
            )
            conn.commit()

    def test_two_completed_in_same_family_ok(self, engine) -> None:
        pid = str(_uuid.uuid4())
        fid = str(_uuid.uuid4())

        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        for status_val in ("completed", "cancelled"):
            with engine.connect() as conn:
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, workflow_version, "
                        "name, original_requirement, status) "
                        "VALUES (gen_random_uuid(), :pid, :fid, :v, 'test', 'req', :status)"
                    ),
                    {
                        "pid": pid,
                        "fid": fid,
                        "v": 1 if status_val == "completed" else 2,
                        "status": status_val,
                    },
                )
                conn.commit()


class TestForeignKeyConstraint:
    """wo_project_id_fkey——project 存在性约束。"""

    def test_missing_project_rejected(self, engine) -> None:
        with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, "
                        "name, original_requirement) "
                        "VALUES (gen_random_uuid(), :pid, :fid, 'test', 'req')"
                    ),
                    {"pid": str(_uuid.uuid4()), "fid": str(_uuid.uuid4())},
                )
                conn.commit()


class TestPhaseCheckConstraint:
    """wo_phase_check——只允许四阶段值。"""

    def test_illegal_phase_rejected(self, engine) -> None:
        pid = str(_uuid.uuid4())
        with engine.connect() as conn:
            conn.execute(text("INSERT INTO projects (id, name) VALUES (:id, 'test')"), {"id": pid})
            conn.commit()

        with engine.connect() as conn:
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO work_orders (id, project_id, family_id, "
                        "name, original_requirement, phase) "
                        "VALUES (gen_random_uuid(), :pid, :fid, 'test', 'req', 'bad_phase')"
                    ),
                    {"pid": pid, "fid": str(_uuid.uuid4())},
                )
                conn.commit()
