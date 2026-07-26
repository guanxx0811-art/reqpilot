"""智谱 HTTP 私有基础设施——不成为 application port。

共享 _post_with_retry、_handle_response、_backoff 等。
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable

import httpx

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelGatewayError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
)

_READABLE_STATUS = frozenset(range(200, 300))

#: 默认最大总尝试次数（含初次）。
_DEFAULT_MAX_ATTEMPTS_CAP = 5


class _ZhipuHttpClient:
    """httpx 封装——共用认证、重试与错误映射。"""

    def __init__(
        self,
        *,
        api_key: str,
        timeout: float = 180.0,
        max_retries: int = 2,
        max_attempts_cap: int = _DEFAULT_MAX_ATTEMPTS_CAP,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("api_key 不能为空白")
        if not (timeout > 0 and math.isfinite(timeout)):
            raise ValueError("timeout 必须 > 0 且有限")
        if isinstance(max_retries, bool):
            raise ValueError("max_retries 不允许 bool")
        if not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries 必须 >= 0")
        self._api_key = api_key
        self._timeout = timeout
        self._total_attempts = max_retries + 1
        if self._total_attempts > max_attempts_cap:
            self._total_attempts = max_attempts_cap
        self._sleeper = sleeper or time.sleep

    def post(self, url: str, body: dict[str, object], request_id: str) -> dict[str, object]:
        """发送 POST 请求，含有限重试。

        仅 429 和 transient（连接/超时/5xx）可重试；其他立即抛出。
        """
        for attempt in range(self._total_attempts):
            try:
                return self._do_post(url, body)
            except (ModelTransientError, ModelRateLimitError):
                if attempt == self._total_attempts - 1:
                    raise
                self._sleeper(_backoff(attempt))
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


def _handle_response(resp: httpx.Response) -> dict[str, object]:
    status = resp.status_code
    if status in _READABLE_STATUS:
        pass  # fall through to JSON parse
    elif status in (401, 403):
        raise ModelAuthenticationError("模型 API 认证失败")
    elif status == 429:
        raise ModelRateLimitError("模型 API 限流 (429)")
    elif 300 <= status < 400:
        raise ModelGatewayError(f"模型 API 重定向 (HTTP {status})，不跟随")
    elif 400 <= status < 500:
        raise ModelGatewayError(f"模型 API 客户端错误 (HTTP {status})")
    elif 500 <= status < 600:
        raise ModelTransientError(f"模型 API 服务端错误 (HTTP {status})")
    else:
        raise ModelGatewayError(f"模型 API 未知状态码 (HTTP {status})")

    try:
        data = resp.json()
    except ValueError:
        raise ModelProtocolError("模型响应非 JSON") from None

    if not isinstance(data, dict):
        raise ModelProtocolError("模型响应格式错误")
    return data


def _backoff(attempt: int) -> float:
    return float(min(1.0 * (2**attempt), 30.0))
