"""PostgresSaver Adapter——同步 DSN normalizer、checkpointer 生命周期与 setup。

使用同步 PostgresSaver，不导入 AsyncPostgresSaver。
不使用 asyncio.run()。

PostgresSaver.from_conn_string() 在 langgraph-checkpoint-postgres 3.x 中
返回一个 context manager，需通过 `with cm as saver:` 进入。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver

_SUPPORTED_PREFIXES = frozenset({"postgresql://", "postgres://", "postgresql+psycopg://"})


def normalize_postgres_dsn(database_url: str) -> str:
    """将项目 SQLAlchemy DSN 规范化为 PostgresSaver 可接受的格式。

    - 将 `postgresql+psycopg://` 转换为 `postgresql://`。
    - `postgresql://` 与 `postgres://` 原样通过。
    - 其他 dialect 明确拒绝。
    - 错误消息不含完整 DSN。
    """
    dsn = database_url.strip()
    if not dsn:
        raise ValueError("database_url 不能为空")

    for prefix in _SUPPORTED_PREFIXES:
        if dsn.startswith(prefix):
            if prefix == "postgresql+psycopg://":
                return "postgresql://" + dsn[len("postgresql+psycopg://") :]
            return dsn

    raise ValueError("不支持的 database URL dialect，仅允许 postgresql/postgres")


@contextmanager
def open_postgres_checkpointer(
    database_url: str,
) -> Iterator[PostgresSaver]:
    """打开同步 PostgresSaver context manager。

    不在每次 open 时隐式 setup。不吞掉数据库异常。
    """
    normalized = normalize_postgres_dsn(database_url)
    cm = PostgresSaver.from_conn_string(normalized)
    with cm as checkpointer:
        yield checkpointer


def setup_postgres_checkpointer(database_url: str) -> None:
    """执行 PostgresSaver 的表初始化（幂等）。

    打开 saver → setup → 关闭。允许重复执行。
    不创建 Alembic Migration。不自行执行 checkpoint DDL。
    """
    normalized = normalize_postgres_dsn(database_url)
    cm = PostgresSaver.from_conn_string(normalized)
    with cm as checkpointer:
        checkpointer.setup()
