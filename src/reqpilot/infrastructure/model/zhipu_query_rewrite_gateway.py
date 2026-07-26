"""ZhipuQueryRewriteGateway：智谱 chat/completions → single rewritten query。

仅实现 QueryRewriteGateway 端口，不暴露 rerank 方法。
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from reqpilot.domain.errors import (
    ModelConfigurationError,
    ModelInvalidOutputError,
    ModelProtocolError,
)
from reqpilot.domain.retrieval.model_types import QueryRewriteResponse
from reqpilot.infrastructure.model._zhipu_http import _ZhipuHttpClient


def _validate_pos_int(value: object, name: str) -> None:
    if isinstance(value, bool):
        raise ValueError(f"{name} 不允许 bool")
    if not isinstance(value, int):
        raise ValueError(f"{name} 必须为 int")
    if value <= 0:
        raise ValueError(f"{name} 必须 > 0")


class ZhipuQueryRewriteGateway:
    """智谱 Query Rewrite HTTP adapter。

    构造时不联网；仅实现 QueryRewriteGateway 端口。
    """

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        model: str = "glm-5.2",
        timeout: float = 180.0,
        max_retries: int = 2,
        rewrite_max_chars: int = 4096,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        if not isinstance(endpoint, str) or not endpoint.strip():
            raise ValueError("endpoint 不能为空白")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model 不能为空白")
        _validate_pos_int(rewrite_max_chars, "rewrite_max_chars")
        self._endpoint = endpoint
        self._model = model
        self._rewrite_max_chars = rewrite_max_chars
        self._http = _ZhipuHttpClient(
            api_key=api_key,
            timeout=timeout,
            max_retries=max_retries,
            sleeper=sleeper,
        )

    # ------------------------------------------------------------------ #
    # QueryRewriteGateway
    # ------------------------------------------------------------------ #

    def rewrite_query(self, text: str) -> str:
        """调用 chat/completions，返回 single rewritten query str。

        输入非空校验；输出空白/超长 → ModelInvalidOutputError；
        协议损坏 → ModelProtocolError。
        """
        if not text or not text.strip():
            raise ModelConfigurationError("query text 不能为空白")

        request_id = str(uuid.uuid4())
        body = {
            "model": self._model,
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

        resp_body = self._http.post(self._endpoint, body, request_id)
        content = _extract_chat_content(resp_body, request_id)

        try:
            parsed = QueryRewriteResponse.model_validate_json(content)
        except Exception:
            raise ModelProtocolError("Query Rewrite response JSON 不符合 schema") from None

        cleaned = parsed.rewritten_query.strip()
        if not cleaned:
            raise ModelInvalidOutputError("rewritten_query 为空白")
        if len(cleaned) > self._rewrite_max_chars:
            raise ModelInvalidOutputError(
                f"rewritten_query 超过最大长度 {self._rewrite_max_chars}"
            )
        return cleaned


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
