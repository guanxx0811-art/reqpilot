"""Migration 空库 upgrade -> downgrade -> upgrade 测试。"""

from __future__ import annotations

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect

from alembic import command


def _make_alembic_config(url: str) -> AlembicConfig:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_migration_up_down_up(isolated_database_url: str) -> None:
    cfg = _make_alembic_config(isolated_database_url)

    # upgrade
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    assert {"projects", "documents", "document_versions"} <= names

    # downgrade
    command.downgrade(cfg, "base")
    engine = create_engine(isolated_database_url, future=True)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    assert "projects" not in names
    assert "documents" not in names
    assert "document_versions" not in names

    # upgrade again
    command.upgrade(cfg, "head")
    engine = create_engine(isolated_database_url, future=True)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    assert {"projects", "documents", "document_versions"} <= names
