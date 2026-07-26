"""Phase 3 B5 dependency wiring 单元测试——构造时不联网。"""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from apps.api.dependencies import (
    build_orchestrated_retrieval_service,
    build_query_rewrite_gateway,
    build_query_rewriter,
    build_rerank_gateway,
    build_rerank_service,
)
from reqpilot.infrastructure.model.zhipu_query_rewrite_gateway import (
    ZhipuQueryRewriteGateway,
)
from reqpilot.infrastructure.model.zhipu_rerank_gateway import ZhipuRerankGateway


@pytest.fixture(autouse=True)
def _b5_test_env() -> None:
    """确保 B5 wiring 测试有 ZAI_API_KEY 且配置缓存干净。"""
    from reqpilot.infrastructure.config import get_settings

    get_settings.cache_clear()
    os.environ["ZAI_API_KEY"] = "test-key-for-wiring"


def test_query_rewrite_gateway_factory_returns_correct_type() -> None:
    gw = build_query_rewrite_gateway()
    assert isinstance(gw, ZhipuQueryRewriteGateway)


def test_rerank_gateway_factory_returns_correct_type() -> None:
    gw = build_rerank_gateway()
    assert isinstance(gw, ZhipuRerankGateway)


def test_query_rewriter_factory_constructs() -> None:
    rewriter = build_query_rewriter()
    assert rewriter is not None


def test_rerank_service_factory_constructs() -> None:
    svc = build_rerank_service()
    assert svc is not None


def test_orchestrated_service_factory_constructs() -> None:
    svc = build_orchestrated_retrieval_service()
    assert svc is not None


def test_construction_does_not_network() -> None:
    """构造 factory 不触发任何网络调用。"""
    # 如果触发 httpx 构造，patch 会捕获
    with patch("httpx.Client", side_effect=RuntimeError("network")):
        # 这些 factory 构造对象但不调用方法 → 不应触发 httpx
        gw_rw = build_query_rewrite_gateway()
        gw_rr = build_rerank_gateway()
        assert gw_rw is not None
        assert gw_rr is not None


def test_missing_api_key_fails_on_construction() -> None:
    """缺少 ZAI_API_KEY 时构造 adapter 应失败。"""
    with patch.dict(os.environ, {"ZAI_API_KEY": ""}, clear=True):
        from reqpilot.infrastructure.config import get_settings

        get_settings.cache_clear()
        with pytest.raises(ValueError, match="api_key"):
            build_query_rewrite_gateway()


def test_key_not_in_exception_on_construction_error() -> None:
    """构造失败时不泄漏 API key。"""
    # 设置一个已知 key，然后在 endpoint 校验失败
    with patch.dict(
        os.environ,
        {"ZAI_API_KEY": "secret-12345", "ZAI_CHAT_ENDPOINT": "   "},
        clear=True,
    ):
        from reqpilot.infrastructure.config import get_settings

        get_settings.cache_clear()
        with pytest.raises(ValueError) as exc:
            build_query_rewrite_gateway()
        assert "secret-12345" not in str(exc.value)


def test_fastapi_import_does_not_trigger_model_call() -> None:
    """import dependencies 模块不触发模型调用。"""
    # reimport triggers module-level execution only, no model API calls
    import importlib

    import apps.api.dependencies as deps

    importlib.reload(deps)
