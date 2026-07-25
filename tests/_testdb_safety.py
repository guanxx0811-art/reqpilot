"""测试数据库名称的安全校验。

供 ``tests/conftest.py`` 与对应单元测试共用同一个校验函数，避免用 ``assert`` 保护
CREATE/DROP DATABASE 等 destructive 操作。
"""

from __future__ import annotations

import re

# 仅允许 reqpilot_test_ + 恰好 8 个小写十六进制字符，与 conftest 中 uuid4().hex[:8] 一致。
_TEST_DATABASE_NAME_PATTERN = re.compile(r"^reqpilot_test_[0-9a-f]{8}$")


def _validate_test_database_name(name: str) -> None:
    """校验测试数据库名称：必须完全匹配 reqpilot_test_<8 hex>，否则 raise。"""
    if not _TEST_DATABASE_NAME_PATTERN.fullmatch(name):
        raise RuntimeError(f"非法测试数据库名称，拒绝 destructive 操作: {name!r}")
