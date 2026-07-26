"""Settings B1 配置单元测试。"""

from __future__ import annotations

from reqpilot.infrastructure.config import Settings


def test_storage_defaults() -> None:
    s = Settings()
    assert s.storage_root == "./var/storage"
    assert s.max_upload_size == 20_971_520
