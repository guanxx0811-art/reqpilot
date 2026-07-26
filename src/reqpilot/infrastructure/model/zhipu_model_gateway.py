"""ZhipuModelGateway：基于 httpx 的智谱文本生成与 rerank HTTP adapter。

同时实现 QueryRewriteGateway 与 RerankGateway 两个窄端口。
构造不联网；网络调用仅在显式方法调用时发生。
"""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Callable

import httpx

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelGatewayError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
)
from reqpilot.domain.retrieval.model_types import QueryRewriteResponse, RerankScore

# 最大总尝试次数（含初次）。
_MAX_ATTEMPTS_CAP = 5


class ZhipuModelGateway:
    """智谱 HTTP 模型网关。

    同时实现 QueryRewriteGateway 与 RerankGateway 端口。
    """

    def __init__(
        self,
        *,
        chat_endpoint: str,
        rerank_endpoint: str,
        api_key: str,
        chat_model: str = "glm-5.2",
        rerank_model: str = "rerank",
        timeout: float = 180.0,
        max_retries: int = 2,
        rewrite_max_chars: int = 4096,
        rerank_max_query_chars: int = 4096,
        rerank_max_documents: int = 128,
        rerank_max_document_chars: int = 4096,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        _validate_nonempty_str(chat_endpoint, "chat_endpoint")
        _validate_nonempty_str(rerank_endpoint, "rerank_endpoint")
        _validate_nonempty_str(api_key, "api_key")
        _validate_nonempty_str(chat_model, "chat_model")
        _validate_nonempty_str(rerank_model, "rerank_model")
        if not (timeout > 0 and math.isfinite(timeout)):
            raise ValueError("timeout 必须 > 0 且有限")
        _validate_nonneg_int(max_retries, "max_retries")
        _validate_pos_int(rewrite_max_chars, "rewrite_max_chars")
        _validate_pos_int(rerank_max_query_chars, "rerank_max_query_chars")
        _validate_pos_int(rerank_max_documents, "rerank_max_documents")
        _validate_pos_int(rerank_max_document_chars, "rerank_max_document_chars")
        self._chat_endpoint = chat_endpoint
        self._rerank_endpoint = rerank_endpoint
        self._api_key = api_key
        self._chat_model = chat_model
        self._rerank_model = rerank_model
        self._timeout = timeout
        self._max_retries = min(max_retries + 1, _MAX_ATTEMPTS_CAP)
        self._rewrite_max_chars = rewrite_max_chars
        self._rerank_max_query_chars = rerank_max_query_chars
        self._rerank_max_documents = rerank_max_documents
        self._rerank_max_document_chars = rerank_max_document_chars
        self._sleeper = sleeper or time.sleep

    # ------------------------------------------------------------------ #
    # QueryRewriteGateway
    # ------------------------------------------------------------------ #

    def rewrite_query(self, text: str) -> str:
        """调用 chat/completions，返回 single rewritten query str。"""
        if not text or not text.strip():
            raise ModelConfigurationError("query text 不能为空白")

        request_id = str(uuid.uuid4())
        body = {
            "model": self._chat_model,
            "messages": [
                {"role": "system", "content": _REWRITE_SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            "stream": False,
            "thinking": {"type": "disabled"},
            "do_sample": False,
            "response_format": {"type": "json_object"},
            "max_tokens": 256,
            "request_id": request_id,
        }

        resp_body = self._retryable_post(
            self._chat_endpoint,
            body,
            request_id,
        )

        content = _extract_chat_content(resp_body, request_id)
        try:
            parsed = QueryRewriteResponse.model_validate_json(content)
        except Exception:
            raise ModelProtocolError("Query Rewrite response JSON 不符合 schema") from None

        try:
            return parsed.validated_rewrite()
        except ValueError as e:
            raise ModelProtocolError(str(e)) from None

    # ------------------------------------------------------------------ #
    # RerankGateway
    # ------------------------------------------------------------------ #

    def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        """调用 /rerank，返回按 index 顺序的 RerankScore 列表。"""
        if not query or not query.strip():
            raise ModelConfigurationError("rerank query 不能为空白")
        if not documents:
            raise ModelConfigurationError("rerank documents 不能为空")

        request_id = str(uuid.uuid4())
        body: dict[str, object] = {
            "model": self._rerank_model,
            "query": query,
            "documents": documents,
            "top_n": 0,
            "return_documents": False,
            "return_raw_scores": False,
            "request_id": request_id,
        }

        resp_body = self._retryable_post(
            self._rerank_endpoint,
            body,
            request_id,
        )

        return _parse_rerank_results(resp_body, len(documents), request_id)

    # ------------------------------------------------------------------ #
    # HTTP helpers
    # ------------------------------------------------------------------ #

    def _retryable_post(
        self,
        url: str,
        body: dict[str, object],
        request_id: str,
    ) -> dict[str, object]:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                return self._do_post(url, body)
            except ModelTransientError:
                last_exc = None  # transient 被捕获后不再保留
                if attempt == self._max_retries - 1:
                    raise
                self._sleeper(_backoff(attempt))
            except ModelRateLimitError:
                if attempt == self._max_retries - 1:
                    raise
                self._sleeper(_backoff(attempt))
            except ModelGatewayError:
                raise
        # 理论上不可达（transient 耗尽会 raise），但安全兜底
        if last_exc is not None:
            raise last_exc
        raise ModelGatewayError(f"模型请求失败，request_id={request_id}")

    def _do_post(self, url: str, body: dict[str, object]) -> dict[str, object]:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    url,
                    json=body,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                )
        except httpx.TimeoutException:
            raise ModelTransientError("模型请求超时") from None
        except httpx.ConnectError:
            raise ModelTransientError("模型连接失败") from None
        except httpx.TransportError:
            raise ModelTransientError("模型网络错误") from None
        except httpx.HTTPError:
            raise ModelTransientError("模型请求失败") from None

        return _handle_response(resp)


# ------------------------------------------------------------------ #
# 独立函数
# ------------------------------------------------------------------ #


def _handle_response(resp: httpx.Response) -> dict[str, object]:
    status = resp.status_code
    if status == 401 or status == 403:
        raise ModelAuthenticationError("模型 API 认证失败")
    if status == 429:
        raise ModelRateLimitError("模型 API 限流 (429)")
    if 400 <= status < 500:
        raise ModelGatewayError(f"模型 API 客户端错误 (HTTP {status})")
    if 500 <= status < 600:
        raise ModelTransientError(f"模型 API 服务端错误 (HTTP {status})")

    try:
        data = resp.json()
    except ValueError:
        raise ModelProtocolError("模型响应非 JSON") from None

    if not isinstance(data, dict):
        raise ModelProtocolError("模型响应格式错误")
    return data


def _extract_chat_content(body: dict[str, object], request_id: str) -> str:
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise ModelProtocolError("chat completion choices 缺失或数量异常")
    choice = choices[0]
    if not isinstance(choice, dict):
        raise ModelProtocolError("chat completion choice 格式错误")
    msg = choice.get("message")
    if not isinstance(msg, dict):
        raise ModelProtocolError("chat completion message 格式错误")
    content = msg.get("content")
    if not isinstance(content, str):
        raise ModelProtocolError("chat completion content 类型错误")
    return content


def _parse_rerank_results(
    body: dict[str, object],
    expected_count: int,
    request_id: str,
) -> list[RerankScore]:
    results = body.get("results")
    if not isinstance(results, list):
        raise ModelProtocolError("rerank results 非列表")

    if len(results) != expected_count:
        raise ModelProtocolError(f"rerank 返回数量不符: 期望 {expected_count}，实际 {len(results)}")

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


def _backoff(attempt: int) -> float:
    return float(min(1.0 * (2**attempt), 30.0))


# ------------------------------------------------------------------ #
# 校验
# ------------------------------------------------------------------ #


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


def _validate_nonneg_int(value: object, name: str) -> None:
    if isinstance(value, bool):
        raise ValueError(f"{name} 不允许 bool")
    if not isinstance(value, int):
        raise ValueError(f"{name} 必须为 int")
    if value < 0:
        raise ValueError(f"{name} 必须 >= 0")


# ------------------------------------------------------------------ #
# System prompt
# ------------------------------------------------------------------ #

_REWRITE_SYSTEM_PROMPT = """\
You are a retrieval query rewriter. Your ONLY job is to rewrite a user's question \
into a more effective search query.

Rules:
- DO NOT answer the question.
- DO NOT generate facts.
- DO NOT add specific entities that are not present in the original query.
- DO NOT output markdown or explanatory text.
- Return ONLY a JSON object with a single key "rewritten_query".

Output format:
{"rewritten_query": "<rewritten query here>"}"""
