"""Phase 3 B5 智谱真实模型 smoke test 骨架。

真实调用智谱 API——仅当 REQPILOT_RUN_REAL_MODEL_TESTS=1 且 ZAI_API_KEY 非空时运行。
默认不运行，不纳入常规 pytest 流程。
"""

from __future__ import annotations

import os

import pytest

from reqpilot.infrastructure.config import get_settings
from reqpilot.infrastructure.model.zhipu_query_rewrite_gateway import (
    ZhipuQueryRewriteGateway,
)
from reqpilot.infrastructure.model.zhipu_rerank_gateway import ZhipuRerankGateway


def _require_real_model() -> None:
    if os.environ.get("REQPILOT_RUN_REAL_MODEL_TESTS") != "1":
        pytest.skip("REQPILOT_RUN_REAL_MODEL_TESTS 不为 1")
    settings = get_settings()
    if not settings.zai_api_key.strip():
        pytest.skip("ZAI_API_KEY 未配置")


def _build_rewrite_gateway() -> ZhipuQueryRewriteGateway:
    s = get_settings()
    return ZhipuQueryRewriteGateway(
        endpoint=s.zai_chat_endpoint,
        api_key=s.zai_api_key,
        model=s.model_fast,
        timeout=s.model_timeout_seconds,
        max_retries=s.model_max_retries,
        rewrite_max_chars=s.query_rewrite_max_chars,
    )


def _build_rerank_gateway() -> ZhipuRerankGateway:
    s = get_settings()
    return ZhipuRerankGateway(
        endpoint=s.zai_rerank_endpoint,
        api_key=s.zai_api_key,
        model=s.model_rerank,
        timeout=s.model_timeout_seconds,
        max_retries=s.model_max_retries,
        max_query_chars=s.rerank_max_query_chars,
        max_documents=s.rerank_max_documents,
        max_document_chars=s.rerank_max_document_chars,
    )


@pytest.mark.real_model
def test_query_rewrite_smoke() -> None:
    """最小 Query Rewrite smoke test——不验证内容质量，只验证协议连通性。"""
    _require_real_model()
    gw = _build_rewrite_gateway()
    result = gw.rewrite_query("用户如何重置密码")
    assert isinstance(result, str)
    assert result.strip()
    assert len(result) <= 4096


@pytest.mark.real_model
def test_rerank_smoke() -> None:
    """最小 Rerank smoke test——单候选，只验证协议连通性。"""
    _require_real_model()
    gw = _build_rerank_gateway()
    results = gw.rerank(
        "authentication security requirements",
        ["The system shall support multi-factor authentication."],
    )
    assert len(results) == 1
    assert results[0].index == 0
    assert isinstance(results[0].relevance_score, float)
