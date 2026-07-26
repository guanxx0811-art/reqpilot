"""ZhipuRerankGateway：智谱独立 /rerank API adapter。

仅实现 RerankGateway 端口，不暴露 rewrite 方法。
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Callable

from reqpilot.domain.errors import (
    ModelConfigurationError,
    ModelProtocolError,
    RerankInputLimitError,
)
from reqpilot.domain.retrieval.model_types import RerankScore
from reqpilot.infrastructure.model._zhipu_http import _ZhipuHttpClient


def _validate_nonempty_str(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} 不能为空白")


def _validate_pos_int(value: object, name: str) -> None:
    if isinstance(value, bool):
        raise ValueError(f"{name} 不允许 bool")
    if not isinstance(value, int):
        raise ValueError(f"{name} 必须为 int")
    if value <= 0:
        raise ValueError(f"{name} 必须 > 0")


class ZhipuRerankGateway:
    """智谱独立 Rerank HTTP adapter。

    构造时不联网；仅实现 RerankGateway 端口。
    """

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        model: str = "rerank",
        timeout: float = 180.0,
        max_retries: int = 2,
        max_query_chars: int = 4096,
        max_documents: int = 128,
        max_document_chars: int = 4096,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        _validate_nonempty_str(endpoint, "endpoint")
        _validate_nonempty_str(model, "model")
        _validate_pos_int(max_query_chars, "max_query_chars")
        _validate_pos_int(max_documents, "max_documents")
        _validate_pos_int(max_document_chars, "max_document_chars")
        self._endpoint = endpoint
        self._model = model
        self._max_query_chars = max_query_chars
        self._max_documents = max_documents
        self._max_document_chars = max_document_chars
        self._http = _ZhipuHttpClient(
            api_key=api_key,
            timeout=timeout,
            max_retries=max_retries,
            sleeper=sleeper,
        )

    # ------------------------------------------------------------------ #
    # RerankGateway
    # ------------------------------------------------------------------ #

    def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        """调用 /rerank，返回按 index 顺序的 RerankScore 列表。

        防御性校验：query 非空、文档非空且长度/数量在限制内。
        超过限制 → RerankInputLimitError（不发送 HTTP 请求）。
        """
        self._validate_query(query)
        self._validate_documents(documents)

        request_id = str(uuid.uuid4())
        body: dict[str, object] = {
            "model": self._model,
            "query": query,
            "documents": documents,
            "top_n": 0,
            "return_documents": False,
            "return_raw_scores": False,
            "request_id": request_id,
        }

        resp_body = self._http.post(self._endpoint, body, request_id)
        return _parse_rerank_results(resp_body, len(documents))

    # ------------------------------------------------------------------ #
    # 防御性校验
    # ------------------------------------------------------------------ #

    def _validate_query(self, query: str) -> None:
        if not query or not query.strip():
            raise ModelConfigurationError("rerank query 不能为空白")
        if len(query) > self._max_query_chars:
            raise RerankInputLimitError(
                f"rerank query 超长: {len(query)} > {self._max_query_chars}"
            )

    def _validate_documents(self, documents: list[str]) -> None:
        if not documents:
            raise ModelConfigurationError("rerank documents 不能为空")
        if len(documents) > self._max_documents:
            raise RerankInputLimitError(
                f"rerank documents 数量超限: {len(documents)} > {self._max_documents}"
            )
        for i, doc in enumerate(documents):
            if not isinstance(doc, str) or not doc.strip():
                raise RerankInputLimitError(f"rerank document[{i}] 为空白")
            if len(doc) > self._max_document_chars:
                raise RerankInputLimitError(
                    f"rerank document[{i}] 超长: {len(doc)} > {self._max_document_chars}"
                )


def _parse_rerank_results(
    body: dict[str, object],
    expected_count: int,
) -> list[RerankScore]:
    results = body.get("results")
    if not isinstance(results, list):
        raise ModelProtocolError("rerank results 非列表")

    if len(results) != expected_count:
        raise ModelProtocolError(
            f"rerank 返回数量不符: 期望 {expected_count}，实际 {len(results)}"
        )

    indexed: dict[int, float] = {}
    for item in results:
        if not isinstance(item, dict):
            raise ModelProtocolError("rerank result 元素格式错误")
        idx = item.get("index")
        if isinstance(idx, bool) or not isinstance(idx, int):
            raise ModelProtocolError("rerank index 非法")
        if idx < 0 or idx >= expected_count:
            raise ModelProtocolError("rerank index 越界")
        if idx in indexed:
            raise ModelProtocolError(f"rerank index 重复: {idx}")
        score = item.get("relevance_score")
        if isinstance(score, bool) or not isinstance(score, int | float):
            raise ModelProtocolError("rerank relevance_score 非法")
        fscore = float(score)
        if not math.isfinite(fscore):
            raise ModelProtocolError("rerank relevance_score 非有限数值")
        indexed[idx] = fscore

    if set(indexed.keys()) != set(range(expected_count)):
        raise ModelProtocolError("rerank index 不完整")

    return [RerankScore(index=i, relevance_score=indexed[i]) for i in range(expected_count)]
