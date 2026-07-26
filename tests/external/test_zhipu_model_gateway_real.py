"""Phase 3 B5 智谱真实模型 smoke test 骨架。

真实调用智谱 API——仅当 REQPILOT_RUN_REAL_MODEL_TESTS=1 且 ZAI_API_KEY 非空时运行。
默认不运行，不纳入常规 pytest 流程。
"""

from __future__ import annotations

import os

import pytest

from reqpilot.infrastructure.config import get_settings
from reqpilot.infrastructure.model.zhipu_model_gateway import ZhipuModelGateway


def _require_real_model() -> None:
    if os.environ.get("REQPILOT_RUN_REAL_MODEL_TESTS") != "1":
        pytest.skip("REQPILOT_RUN_REAL_MODEL_TESTS 不为 1")
    settings = get_settings()
    if not settings.zai_api_key.strip():
        pytest.skip("ZAI_API_KEY 未配置")


def _build_gateway() -> ZhipuModelGateway:
    settings = get_settings()
    return ZhipuModelGateway(
        chat_endpoint=settings.zai_chat_endpoint,
        rerank_endpoint=settings.zai_rerank_endpoint,
        api_key=settings.zai_api_key,
        chat_model=settings.model_fast,
        rerank_model=settings.model_rerank,
        timeout=settings.model_timeout_seconds,
        max_retries=settings.model_max_retries,
        rewrite_max_chars=settings.query_rewrite_max_chars,
        rerank_max_query_chars=settings.rerank_max_query_chars,
        rerank_max_documents=settings.rerank_max_documents,
        rerank_max_document_chars=settings.rerank_max_document_chars,
    )


@pytest.mark.real_model
def test_query_rewrite_smoke() -> None:
    """最小 Query Rewrite smoke test——不验证内容质量，只验证协议连通性。"""
    _require_real_model()
    gw = _build_gateway()
    result = gw.rewrite_query("用户如何重置密码")
    assert isinstance(result, str)
    assert result.strip()
    assert len(result) <= 4096


@pytest.mark.real_model
def test_rerank_smoke() -> None:
    """最小 Rerank smoke test——单候选，只验证协议连通性。"""
    _require_real_model()
    gw = _build_gateway()
    results = gw.rerank(
        "authentication security requirements",
        [
            "The system shall support multi-factor authentication.",
        ],
    )
    assert len(results) == 1
    assert results[0].index == 0
    assert isinstance(results[0].relevance_score, float)
