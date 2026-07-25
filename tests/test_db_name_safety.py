"""测试数据库名称校验单元测试，不创建数据库。"""

from __future__ import annotations

import pytest
from _testdb_safety import _TEST_DATABASE_NAME_PATTERN, _validate_test_database_name

_VALID_NAMES = ["reqpilot_test_0123abcd", "reqpilot_test_deadbeef"]

_INVALID_NAMES = [
    "reqpilot",
    "postgres",
    "template0",
    "reqpilot_test_",
    "reqpilot_test_123",
    "reqpilot_test_0123ABCDE",
    "reqpilot_test_0123abcd_extra",
    "reqpilot_test_0123abcg",
    'reqpilot_test_0123abcd"; DROP DATABASE reqpilot; --',
]


@pytest.mark.parametrize("name", _VALID_NAMES)
def test_valid_test_database_names_accepted(name: str) -> None:
    assert _TEST_DATABASE_NAME_PATTERN.fullmatch(name) is not None
    _validate_test_database_name(name)  # 不抛异常即通过


@pytest.mark.parametrize("name", _INVALID_NAMES)
def test_invalid_test_database_names_rejected(name: str) -> None:
    assert _TEST_DATABASE_NAME_PATTERN.fullmatch(name) is None
    with pytest.raises(RuntimeError):
        _validate_test_database_name(name)
