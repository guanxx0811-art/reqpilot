"""数据库 Session 工厂与请求依赖。"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.infrastructure.config import get_settings


def create_session_factory(database_url: str) -> sessionmaker[Session]:
    """根据 URL 创建同步 Session 工厂。"""
    engine = create_engine(database_url, echo=False, future=True)
    return sessionmaker(bind=engine, class_=Session, expire_on_commit=False, future=True)


_default_factory: sessionmaker[Session] | None = None


def get_default_factory() -> sessionmaker[Session]:
    """业务库默认 Session 工厂（懒加载）。"""
    global _default_factory
    if _default_factory is None:
        _default_factory = create_session_factory(get_settings().database_url)
    return _default_factory


def reset_default_factory() -> None:
    """重置默认工厂，供测试覆盖使用。"""
    global _default_factory
    _default_factory = None


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：每请求一个 Session，成功 commit、异常 rollback、finally close。"""
    session = get_default_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
