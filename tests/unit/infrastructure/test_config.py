"""Settings B1 配置单元测试。"""

from __future__ import annotations

from pathlib import Path

from reqpilot.infrastructure.config import Settings


def test_storage_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.storage_root == "./var/storage"
    assert s.max_upload_size == 20_971_520


def test_embedding_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.embedding_dimension == 1024
    assert s.embedding_batch_size == 16
    assert s.embedding_model == "embedding-3"
    assert s.embedding_endpoint.endswith("/embeddings")
    assert s.qdrant_collection == "reqpilot_chunks"


def test_settings_constructs_without_api_key() -> None:
    s = Settings(_env_file=None, zai_api_key="")
    assert s.zai_api_key == ""
    assert s.embedding_endpoint == "https://open.bigmodel.cn/api/paas/v4/embeddings"


def test_env_example_has_no_real_key() -> None:
    content = Path(".env.example").read_text(encoding="utf-8")
    zai_lines = [ln for ln in content.splitlines() if ln.strip().startswith("ZAI_API_KEY=")]
    assert zai_lines == ["ZAI_API_KEY="]
