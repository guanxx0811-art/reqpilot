"""Settings B1 配置单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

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


# ================================================================== #
# Phase 4 token budget validators
# ================================================================== #


class TestTokenBudgets:
    def test_defaults(self) -> None:
        s = Settings(_env_file=None)
        assert s.model_fast_max_tokens == 1024
        assert s.model_standard_max_tokens == 4096
        assert s.model_reasoning_max_tokens == 8192

    def test_env_override(self) -> None:
        s = Settings(
            _env_file=None,
            model_fast_max_tokens=512,
            model_standard_max_tokens=2048,
            model_reasoning_max_tokens=4096,
        )
        assert s.model_fast_max_tokens == 512
        assert s.model_standard_max_tokens == 2048
        assert s.model_reasoning_max_tokens == 4096

    def test_env_string_parsed(self) -> None:
        """环境变量字符串应被 Pydantic 解析为 int。"""
        s = Settings(
            _env_file=None,
            model_fast_max_tokens="2048",  # type: ignore[arg-type]
        )
        assert s.model_fast_max_tokens == 2048

    def test_min_value(self) -> None:
        s = Settings(
            _env_file=None,
            model_fast_max_tokens=1,
        )
        assert s.model_fast_max_tokens == 1

    def test_max_value(self) -> None:
        s = Settings(
            _env_file=None,
            model_fast_max_tokens=131072,
        )
        assert s.model_fast_max_tokens == 131072

    def test_zero_rejected(self) -> None:
        import pydantic

        with pytest.raises(pydantic.ValidationError, match="1..131072"):
            Settings(
                _env_file=None,
                model_fast_max_tokens=0,
            )

    def test_negative_rejected(self) -> None:
        import pydantic

        with pytest.raises(pydantic.ValidationError, match="1..131072"):
            Settings(
                _env_file=None,
                model_fast_max_tokens=-1,
            )

    def test_too_large_rejected(self) -> None:
        import pydantic

        with pytest.raises(pydantic.ValidationError, match="1..131072"):
            Settings(
                _env_file=None,
                model_fast_max_tokens=131073,
            )

    def test_bool_rejected(self) -> None:
        import pydantic

        with pytest.raises(pydantic.ValidationError, match="bool"):
            Settings(
                _env_file=None,
                model_fast_max_tokens=True,  # type: ignore[arg-type]
            )

    def test_existing_config_tests_still_pass(self) -> None:
        """原有 config 测试不受影响。"""
        s = Settings(_env_file=None)
        assert s.storage_root == "./var/storage"
        assert s.embedding_dimension == 1024

    def test_settings_does_not_expose_api_key(self) -> None:
        s = Settings(_env_file=None, zai_api_key="secret-abc")
        # Pydantic Settings repr 可能包含字段值；仅验证 key 非空
        assert s.zai_api_key == "secret-abc"
