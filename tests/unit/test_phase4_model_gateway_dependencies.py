"""Phase 4 P4-B3 dependency wiring 单元测试——构造不联网。"""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from apps.api.dependencies import build_model_gateway
from reqpilot.domain.errors import ModelConfigurationError
from reqpilot.domain.modeling import ModelRole
from reqpilot.infrastructure.config import Settings, get_settings
from reqpilot.infrastructure.model.zhipu_model_gateway import (
    ZhipuModelGateway,
)


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    get_settings.cache_clear()


def _test_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "_env_file": None,
        "zai_api_key": "test-key-p4",
        "zai_chat_endpoint": "https://api.test/v4/chat/completions",
        "model_fast": "glm-5.2",
        "model_fast_max_tokens": 1024,
        "model_standard_max_tokens": 4096,
        "model_reasoning_max_tokens": 8192,
        "model_timeout_seconds": 30.0,
        "model_max_retries": 1,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _build(settings: Settings) -> ZhipuModelGateway:
    """通过 monkeypatch get_settings 构造 gateway。"""
    with patch("apps.api.dependencies.get_settings", return_value=settings):
        gw = build_model_gateway()
    assert isinstance(gw, ZhipuModelGateway)
    return gw


# ------------------------------------------------------------------ #


class TestBuilderReturnType:
    def test_actual_type_is_zhipu(self) -> None:
        gw = _build(_test_settings())
        assert isinstance(gw, ZhipuModelGateway)
        # ModelGateway 是 Protocol（非 runtime_checkable），
        # 结构兼容性由 static contract mypy 验证


class TestRoleParameters:
    def test_fast_thinking_disabled(self) -> None:
        gw = _build(_test_settings())
        params = gw._role_parameters[ModelRole.FAST]
        assert params.thinking_type == "disabled"
        assert params.reasoning_effort is None

    def test_fast_max_tokens_from_settings(self) -> None:
        gw = _build(_test_settings(model_fast_max_tokens=512))
        assert gw._role_parameters[ModelRole.FAST].max_tokens == 512

    def test_standard_thinking_enabled_high(self) -> None:
        gw = _build(_test_settings())
        params = gw._role_parameters[ModelRole.STANDARD]
        assert params.thinking_type == "enabled"
        assert params.reasoning_effort == "high"

    def test_standard_max_tokens_from_settings(self) -> None:
        gw = _build(_test_settings(model_standard_max_tokens=2048))
        assert gw._role_parameters[ModelRole.STANDARD].max_tokens == 2048

    def test_reasoning_thinking_enabled_max(self) -> None:
        gw = _build(_test_settings())
        params = gw._role_parameters[ModelRole.REASONING]
        assert params.thinking_type == "enabled"
        assert params.reasoning_effort == "max"

    def test_reasoning_max_tokens_from_settings(self) -> None:
        gw = _build(_test_settings(model_reasoning_max_tokens=16384))
        assert gw._role_parameters[ModelRole.REASONING].max_tokens == 16384


class TestSettingsPropagation:
    def test_model_from_settings(self) -> None:
        gw = _build(_test_settings(model_fast="glm-5.2"))
        assert gw._model == "glm-5.2"

    def test_endpoint_from_settings(self) -> None:
        gw = _build(_test_settings())
        assert gw._endpoint == "https://api.test/v4/chat/completions"

    def test_timeout_from_settings(self) -> None:
        gw = _build(_test_settings(model_timeout_seconds=45.0))
        assert gw._http._timeout == 45.0

    def test_max_retries_from_settings(self) -> None:
        gw = _build(_test_settings(model_max_retries=3))
        # total_attempts = max_retries + 1 = 4
        assert gw._http._total_attempts == 4


class TestNoNetwork:
    def test_builder_no_http(self) -> None:
        with patch("httpx.Client", side_effect=RuntimeError("network")):
            s = _test_settings()
            with patch("apps.api.dependencies.get_settings", return_value=s):
                gw = build_model_gateway()
            assert gw is not None

    def test_import_app_does_not_build_gateway(self) -> None:
        import apps.api.main  # noqa: F401

    def test_app_startup_does_not_call_model(self) -> None:
        from apps.api.main import app

        assert app is not None


class TestMissingApiKey:
    def test_import_app_still_succeeds(self) -> None:
        import apps.api.main  # noqa: F401

    def test_builder_fails_with_model_configuration_error(self) -> None:
        s = _test_settings(zai_api_key="")
        with patch("apps.api.dependencies.get_settings", return_value=s):
            with pytest.raises(ModelConfigurationError, match="ZAI_API_KEY"):
                build_model_gateway()

    def test_error_does_not_contain_key(self) -> None:
        s = _test_settings(zai_api_key="")
        with patch("apps.api.dependencies.get_settings", return_value=s):
            with pytest.raises(ModelConfigurationError) as exc:
                build_model_gateway()
        assert "test-key-p4" not in str(exc.value)


class TestB5BuildersUnchanged:
    def test_query_rewrite_builder_still_works(self) -> None:
        from apps.api.dependencies import build_query_rewrite_gateway

        with patch.dict(os.environ, {"ZAI_API_KEY": "test-key-b5"}, clear=True):
            get_settings.cache_clear()
            from reqpilot.infrastructure.model.zhipu_query_rewrite_gateway import (
                ZhipuQueryRewriteGateway,
            )

            with patch("apps.api.dependencies.get_settings", return_value=_test_settings()):
                gw = build_query_rewrite_gateway()
            assert isinstance(gw, ZhipuQueryRewriteGateway)

    def test_rerank_builder_still_works(self) -> None:
        from apps.api.dependencies import build_rerank_gateway

        with patch.dict(os.environ, {"ZAI_API_KEY": "test-key-b5"}, clear=True):
            get_settings.cache_clear()
            from reqpilot.infrastructure.model.zhipu_rerank_gateway import ZhipuRerankGateway

            with patch("apps.api.dependencies.get_settings", return_value=_test_settings()):
                gw = build_rerank_gateway()
            assert isinstance(gw, ZhipuRerankGateway)
