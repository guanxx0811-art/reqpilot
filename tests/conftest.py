"""pytest 共享 fixture：随机测试库与事务隔离 Session。"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import uuid4

import pytest
from _testdb_safety import _validate_test_database_name
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.infrastructure.config import get_settings


def _admin_engine() -> Engine:
    settings = get_settings()
    return create_engine(settings.admin_database_url, isolation_level="AUTOCOMMIT", future=True)


def _test_db_url(db_name: str) -> str:
    settings = get_settings()
    return (
        f"postgresql+psycopg://{settings.postgres_user}:{settings.postgres_password}"
        f"@{settings.postgres_host}:{settings.postgres_port}/{db_name}"
    )


def _make_alembic_config(url: str) -> AlembicConfig:
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _create_test_db() -> str:
    db_name = f"reqpilot_test_{uuid4().hex[:8]}"
    _validate_test_database_name(db_name)
    engine = _admin_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    finally:
        engine.dispose()
    return db_name


def _drop_test_db(db_name: str) -> None:
    _validate_test_database_name(db_name)
    engine = _admin_engine()
    try:
        with engine.connect() as conn:
            _validate_test_database_name(db_name)
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": db_name},
            )
            _validate_test_database_name(db_name)
            conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def test_database_url() -> Iterator[str]:
    """会话级共享测试库。"""
    db_name = _create_test_db()
    url = _test_db_url(db_name)
    try:
        yield url
    finally:
        _drop_test_db(db_name)


@pytest.fixture(scope="session")
def test_engine(test_database_url: str) -> Iterator[Engine]:
    """对共享测试库执行 upgrade head，返回 engine。"""
    command.upgrade(_make_alembic_config(test_database_url), "head")
    engine = create_engine(test_database_url, future=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Iterator[Session]:
    """每测试一个 Session，事务回滚隔离。"""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection, class_=Session, future=True)()
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def isolated_database_url() -> Iterator[str]:
    """独立测试库，供 migration up/down/up 测试使用。"""
    db_name = _create_test_db()
    url = _test_db_url(db_name)
    try:
        yield url
    finally:
        _drop_test_db(db_name)


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """API 测试客户端，覆盖 get_db 使用事务回滚 Session。"""
    from apps.api.main import app
    from reqpilot.infrastructure.database.session import get_db

    def _override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()
