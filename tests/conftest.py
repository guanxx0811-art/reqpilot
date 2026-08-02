"""pytest 共享 fixture：随机测试库与事务隔离 Session。"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from uuid import UUID, uuid4

import pytest
from _testdb_safety import _validate_test_database_name
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from reqpilot.infrastructure.config import get_settings
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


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
def db_connection(test_engine: Engine) -> Iterator[Connection]:
    """每测试一个连接 + 外层事务，teardown 回滚，所有写入不落库。"""
    connection = test_engine.connect()
    transaction = connection.begin()
    try:
        yield connection
    finally:
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def db_session(db_connection: Connection) -> Iterator[Session]:
    """每测试一个 Session，绑定 db_connection 并用 savepoint，commit 不逃逸外层事务。"""
    session = Session(bind=db_connection, join_transaction_mode="create_savepoint", future=True)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def uow_factory(db_connection: Connection) -> Callable[[], SqlAlchemyUnitOfWork]:
    """共享 UoW 工厂：绑定 db_connection 并用 savepoint。

    每次返回新 SqlAlchemyUnitOfWork，其 Session 共享 db_connection 的外层事务；
    uow.commit() 仅释放 savepoint，不提交外层事务，teardown 统一回滚。
    """
    factory = sessionmaker(
        bind=db_connection,
        class_=Session,
        future=True,
        join_transaction_mode="create_savepoint",
    )
    return lambda: SqlAlchemyUnitOfWork(factory)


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
def client(
    db_connection: Connection, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """API 测试客户端，覆盖 get_db 与 get_uow_factory 使用同一连接/事务。

    get_uow_factory 返回的 UoW 绑定 db_connection 并用 savepoint，
    使 DocumentDeletionService 等显式 commit 不逃逸测试事务。
    DELETE 注册的 delete_document_index_task 后台任务经 build_chunk_index 调真实 Qdrant，
    单元 API 测试不应依赖外部 Qdrant，故以 no-op ChunkIndex 替换。
    """
    from apps.api import tasks as tasks_module
    from apps.api.dependencies import get_uow_factory
    from apps.api.main import app
    from reqpilot.infrastructure.database.session import get_db

    uow_session_factory = sessionmaker(
        bind=db_connection,
        class_=Session,
        future=True,
        join_transaction_mode="create_savepoint",
    )

    def _override_get_db() -> Iterator[Session]:
        yield db_session

    def _override_uow_factory() -> Callable[[], SqlAlchemyUnitOfWork]:
        def _factory() -> SqlAlchemyUnitOfWork:
            return SqlAlchemyUnitOfWork(uow_session_factory)

        return _factory

    from apps.api import dependencies as deps_module

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_uow_factory] = _override_uow_factory

    def _override_model_gateway() -> object:
        from tests.fakes.model_gateway import FakeModelGateway

        return FakeModelGateway(
            result=_build_fake_brainstorm_output(),
            provider="fake",
            model="fake-test-model",
        )

    # 必须在模块级替换，因为 get_brainstorm_turn_service 等内部调用不经过 Depends
    monkeypatch.setattr(
        deps_module, "get_model_gateway", _override_model_gateway
    )
    monkeypatch.setattr(tasks_module, "build_chunk_index", lambda: _NoopChunkIndex())
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def _build_fake_brainstorm_output() -> object:
    """构建确定性的 RequirementBrainstormOutput，供集成测试固定使用。"""
    from uuid import uuid4

    from reqpilot.ai.skills.brainstorm_schemas import (
        ConclusionDeltaItem,
        RequirementBrainstormOutput,
        SourceRefOutputItem,
        StructuredDelta,
    )
    from reqpilot.domain.enums import (
        ConclusionCategory,
        ConclusionDeltaAction,
        ConclusionItemStatus,
    )

    return RequirementBrainstormOutput(
        assistant_reply="根据您的需求，已提取以下结论。",
        follow_up_needed=False,
        structured_delta=StructuredDelta(
            actions=[
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.USER_GOAL,
                    content="用户忘记密码时可通过注册邮箱重置密码",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                    assumptions_marker=False,
                    reason="从需求中提取",
                ),
                ConclusionDeltaItem(
                    action=ConclusionDeltaAction.ADD,
                    category=ConclusionCategory.BUSINESS_RULE,
                    content="连续5次登录失败后自动锁定账户",
                    status=ConclusionItemStatus.AI_SUGGESTED,
                    assumptions_marker=False,
                    reason="从需求中提取",
                ),
            ],
            source_refs=[
                SourceRefOutputItem(
                    source_type="user_message",
                    source_id=uuid4(),
                    display_label="用户输入",
                    inference=False,
                ),
            ],
            assumptions=[],
            readiness="partial",
        ),
        readiness="partial",
        assumptions=[],
        warnings=[],
    )


class _NoopChunkIndex:
    """测试用 no-op ChunkIndex，使后台清理任务不触达真实 Qdrant。"""

    def ensure_collection(self) -> None:
        pass

    def upsert_chunks(self, chunks: list[object], vectors: list[list[float]]) -> None:
        pass

    def delete_document_version(self, project_id: UUID, document_version_id: UUID) -> None:
        pass

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        pass

    def search(self, *args: object, **kwargs: object) -> list[object]:
        return []
