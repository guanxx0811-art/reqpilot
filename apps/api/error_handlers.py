"""Phase 3 B6 检索相关集中异常 handler。

仅注册 B6 Retrieval API 会触发的错误类型，不改变旧 route 行为。
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from reqpilot.domain.errors import (
    ChunkIndexError,
    EmbeddingError,
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelGatewayError,
    ModelInvalidOutputError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
    RerankInputLimitError,
    RetrievalSchemaError,
    SparseEncodingError,
    ValidationError,
)

#: 稳定脱敏 detail 文本（不包含 query、key、endpoint 或 traceback）。
_SAFE_DETAILS: dict[type[Exception], str] = {
    ValidationError: "检索请求参数校验失败",
    EmbeddingError: "Embedding 上游服务不可用",
    SparseEncodingError: "Sparse 编码内部错误",
    ChunkIndexError: "检索索引暂不可用",
    RetrievalSchemaError: "检索索引 schema 不兼容",
    ModelConfigurationError: "模型服务配置错误",
    ModelAuthenticationError: "模型服务认证失败",
    ModelProtocolError: "模型上游协议错误",
    ModelInvalidOutputError: "模型输出不符合预期",
    RerankInputLimitError: "Rerank 输入超限",
    ModelRateLimitError: "模型服务限流",
    ModelTransientError: "模型服务临时不可用",
    ModelGatewayError: "模型网关错误",
}

#: (status_code, stable_error_code) 映射，按具体→基类注册顺序。
_ERROR_MAP: list[tuple[type[Exception], int, str]] = [
    (ValidationError, 422, "retrieval_validation_error"),
    (EmbeddingError, 502, "embedding_upstream_error"),
    (SparseEncodingError, 500, "sparse_encoding_error"),
    (ChunkIndexError, 503, "retrieval_index_unavailable"),
    (RetrievalSchemaError, 500, "retrieval_schema_error"),
    (ModelConfigurationError, 500, "model_configuration_error"),
    (ModelAuthenticationError, 502, "model_authentication_error"),
    (ModelProtocolError, 502, "model_protocol_error"),
    (ModelInvalidOutputError, 502, "model_invalid_output_unhandled"),
    (RerankInputLimitError, 500, "rerank_input_limit_unhandled"),
    (ModelRateLimitError, 503, "model_rate_limited"),
    (ModelTransientError, 503, "model_transient_error"),
    (ModelGatewayError, 502, "model_gateway_error"),
]


def _build_handler() -> Any:
    # 按具体→基类顺序注册；第一个匹配的获胜
    async def _handle(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        for exc_type, status, code in _ERROR_MAP:
            if isinstance(exc, exc_type):
                detail = _SAFE_DETAILS.get(exc_type, "检索服务内部错误")
                body = {"error_code": code, "detail": detail}
                headers: dict[str, str] = {}
                if request_id:
                    headers["X-Request-ID"] = request_id
                return JSONResponse(status_code=status, content=body, headers=headers)
        # 未注册类型 → 500
        body = {"error_code": "internal_error", "detail": "检索服务内部错误"}
        hdrs: dict[str, str] = {}
        if request_id:
            hdrs["X-Request-ID"] = request_id
        return JSONResponse(status_code=500, content=body, headers=hdrs)

    return _handle


def register_retrieval_error_handlers(app: FastAPI) -> None:
    """在 FastAPI app 上注册 B6 检索相关统一异常 handler。

    仅添加异常处理器，不注册 route，不影响其他 router 行为。
    """
    handler = _build_handler()
    for exc_type in [et for et, _, _ in _ERROR_MAP]:
        app.add_exception_handler(exc_type, handler)
