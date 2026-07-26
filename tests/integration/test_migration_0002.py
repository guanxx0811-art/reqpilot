"""Migration 0002 升降级与结构测试。"""

from __future__ import annotations

from uuid import uuid4

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect, text

from alembic import command


def _cfg(url: str) -> AlembicConfig:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _tables(url: str) -> set[str]:
    engine = create_engine(url, future=True)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def _columns(url: str, table: str) -> set[str]:
    engine = create_engine(url, future=True)
    try:
        return {c["name"] for c in inspect(engine).get_columns(table)}
    finally:
        engine.dispose()


def test_migration_0002_up_down_up(isolated_database_url: str) -> None:
    cfg = _cfg(isolated_database_url)

    command.upgrade(cfg, "head")
    assert "document_chunks" in _tables(isolated_database_url)
    assert {
        "parse_error",
        "index_status",
        "index_error",
        "processing_started_at",
        "processing_token",
    } <= _columns(isolated_database_url, "document_versions")

    command.downgrade(cfg, "0001")
    assert "document_chunks" not in _tables(isolated_database_url)
    assert "index_status" not in _columns(isolated_database_url, "document_versions")

    command.upgrade(cfg, "head")
    assert "document_chunks" in _tables(isolated_database_url)


def test_index_status_column_no_server_default_after_upgrade(
    isolated_database_url: str,
) -> None:
    cfg = _cfg(isolated_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    try:
        col = next(
            c
            for c in inspect(engine).get_columns("document_versions")
            if c["name"] == "index_status"
        )
        assert col["nullable"] is False
        assert col["default"] is None
    finally:
        engine.dispose()


def test_backfill_old_versions_to_not_indexed(isolated_database_url: str) -> None:
    """0001 旧数据经 0002 升级后 index_status 回填为 not_indexed，且数据不丢失。"""
    cfg = _cfg(isolated_database_url)
    command.upgrade(cfg, "0001")

    pid = uuid4()
    did = uuid4()
    vid = uuid4()
    engine = create_engine(isolated_database_url, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO projects (id, name) VALUES (:id, 'p')"),
                {"id": pid},
            )
            conn.execute(
                text("INSERT INTO documents (project_id, id, title) VALUES (:pid, :id, 'd')"),
                {"pid": pid, "id": did},
            )
            conn.execute(
                text(
                    "INSERT INTO document_versions "
                    "(project_id, document_id, id, version_number, document_type, "
                    "source_kind, filename) "
                    "VALUES (:pid, :did, :id, 1, 'pdf', 'file', 'a.pdf')"
                ),
                {"pid": pid, "did": did, "id": vid},
            )
            conn.commit()
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT index_status, version_number, filename "
                    "FROM document_versions WHERE id = :id"
                ),
                {"id": vid},
            ).one()
            assert row.index_status == "not_indexed"
            assert row.version_number == 1
            assert row.filename == "a.pdf"
    finally:
        engine.dispose()
