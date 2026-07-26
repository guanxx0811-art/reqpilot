"""Phase 3 B6 最小 request ID middleware。

每个请求生成新 UUID，写入 request.state.request_id；
正常和已处理错误响应均带 X-Request-ID header。
不建立 tracing 平台。
"""

from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """为每个请求生成 request_id 并注入到 request.state 和 X-Request-ID header。"""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
