"""DocumentVersionRepository 的 IntegrityError 分类逻辑单元测试。

只测试 ``_constraint_name`` 的异常分类，不连接数据库，使用最小 Fake 构造 SQLAlchemy
IntegrityError。
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from reqpilot.infrastructure.database.repositories.document_version_repository import (
    _VERSION_NUMBER_UNIQUE_CONSTRAINT,
    _constraint_name,
)

_UNIQUE = _VERSION_NUMBER_UNIQUE_CONSTRAINT
_FKEY = "document_versions_project_document_fkey"
_CHECK = "document_versions_file_filename_check"


class _FakeDiag:
    def __init__(self, constraint_name: str | None) -> None:
        self.constraint_name = constraint_name


class _FakePsycopgError(Exception):
    """模拟 psycopg 3 错误：暴露 ``diag.constraint_name``。"""

    def __init__(self, constraint_name: str | None) -> None:
        super().__init__("fake psycopg error")
        self.diag = _FakeDiag(constraint_name)


def _integrity_error(orig: object) -> IntegrityError:
    return IntegrityError(statement="INSERT ...", params={}, orig=orig)  # type: ignore[arg-type]


def test_unique_constraint_identified_as_version_conflict() -> None:
    exc = _integrity_error(_FakePsycopgError(_UNIQUE))
    assert _constraint_name(exc) == _UNIQUE


def test_foreign_key_not_identified_as_version_conflict() -> None:
    exc = _integrity_error(_FakePsycopgError(_FKEY))
    name = _constraint_name(exc)
    assert name == _FKEY
    assert name != _UNIQUE


def test_check_constraint_not_identified_as_version_conflict() -> None:
    exc = _integrity_error(_FakePsycopgError(_CHECK))
    name = _constraint_name(exc)
    assert name == _CHECK
    assert name != _UNIQUE


def test_orig_without_diag_returns_none() -> None:
    exc = _integrity_error(Exception("no diag"))
    assert _constraint_name(exc) is None


def test_diag_constraint_name_none_returns_none() -> None:
    exc = _integrity_error(_FakePsycopgError(None))
    assert _constraint_name(exc) is None
