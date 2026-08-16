"""DeepSeek ModelGateway — OpenAI-compatible chat/completions + JSON mode。

复用 _ZhipuHttpClient（Bearer auth 通用）。DeepSeek V4 Flash 不启用思考模式。
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from typing import TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from reqpilot.application.ports.model_call_recorder import ModelCallRecorder
from reqpilot.domain.enums import ModelCallStatus
from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelEmptyResponseError,
    ModelGatewayError,
    ModelOutputTruncatedError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelSchemaValidationError,
    ModelTransientError,
    ValidationError,
)
from reqpilot.domain.model_calls.entity import ModelCall
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from reqpilot.infrastructure.model._zhipu_http import _ZhipuHttpClient

_HTTP_URL_RE = re.compile(r"^https?://[^\s]+$")

ModelOutputT = TypeVar("ModelOutputT", bound=BaseModel)

# ── Schema instruction (shared with Zhipu) ──


def _build_schema_instruction(schema: type[BaseModel]) -> str:
    json_schema = json.dumps(schema.model_json_schema(), ensure_ascii=False, sort_keys=True)
    return (
        "You MUST return exactly one JSON object matching the schema below. "
        "Do NOT output markdown code fences, backticks, or any text before/after "
        "the JSON. Do NOT add fields outside the schema.\n\n"
        f"Schema:\n{json_schema}\n\n"
        "Output only the JSON object. No explanation, no markdown."
    )


def _build_provider_messages(
    messages: Sequence[ModelMessage], output_schema: type[BaseModel]
) -> list[dict[str, str]]:
    provider: list[dict[str, str]] = []
    provider.append({"role": "system", "content": _build_schema_instruction(output_schema)})
    for msg in messages:
        provider.append({"role": msg.role.value, "content": msg.content})
    return provider


def _build_request_body(
    *, model: str, messages: Sequence[ModelMessage], output_schema: type[BaseModel], max_tokens: int
) -> dict[str, object]:
    return {
        "model": model,
        "messages": _build_provider_messages(messages, output_schema),
        "response_format": {"type": "json_object"},
        "stream": False,
        "max_tokens": max_tokens,
    }


# ── Response parsing (OpenAI-compatible, same as Zhipu envelope) ──


def _parse_envelope(
    body: dict[str, object],
) -> tuple[str, str | None, int | None, int | None, int | None]:
    """返回 (content, finish_reason, prompt_tokens, completion_tokens, total_tokens)。"""
    choices = body.get("choices")
    if not isinstance(choices, list):
        raise ModelProtocolError("chat completion choices 缺失或非列表")
    if len(choices) != 1:
        raise ModelProtocolError(f"choices 长度必须为 1，实际: {len(choices)}")
    choice = choices[0]
    if not isinstance(choice, dict):
        raise ModelProtocolError("chat completion choice 格式错误")

    finish_reason = choice.get("finish_reason")
    if not isinstance(finish_reason, str):
        finish_reason = None
    if finish_reason not in ("stop", "length", None):
        raise ModelProtocolError(f"finish_reason 无效，实际: {finish_reason!r}")

    msg = choice.get("message")
    if not isinstance(msg, dict):
        raise ModelProtocolError("chat completion message 缺失或格式错误")
    content = msg.get("content")
    if not isinstance(content, str) or not content.strip():
        rc = msg.get("reasoning_content")
        _logger = logging.getLogger("reqpilot.model.deepseek")
        _logger.warning(
            "DeepSeek returned empty content. "
            "finish_reason=%s content_type=%s content_len=%s "
            "reasoning_content_len=%s msg_keys=%s choices_count=%s",
            finish_reason,
            type(content).__name__,
            len(str(content)) if content else 0,
            len(str(rc)) if rc else 0,
            list(msg.keys()),
            len(choices),
        )
        raise ModelEmptyResponseError(
            f"模型返回空 content（finish_reason={finish_reason}，"
            f"content_type={type(content).__name__}，"
            f"content_len={len(str(content)) if content else 0}，"
            f"reasoning_content={'有' if rc else '无'}，"
            f"choices={len(choices)}）"
        )

    prompt_tokens, completion_tokens, total_tokens = _parse_usage(body.get("usage"))
    return content, finish_reason, prompt_tokens, completion_tokens, total_tokens


def _parse_json_object(content: str) -> dict[str, object]:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise ModelProtocolError("chat completion content 非合法 JSON") from None
    if not isinstance(parsed, dict):
        raise ModelProtocolError("chat completion content JSON 不是 object")
    return parsed


def _validate_schema[T: BaseModel](parsed: dict[str, object], output_schema: type[T]) -> T:
    try:
        return output_schema.model_validate(parsed)
    except PydanticValidationError as exc:
        raise ModelSchemaValidationError(
            f"schema {output_schema.__name__} 校验失败 ({exc.error_count()} 个错误)"
        ) from exc


_STANDARD_USAGE_KEYS = frozenset({"prompt_tokens", "completion_tokens", "total_tokens"})


def _parse_usage(usage_raw: object) -> tuple[int | None, int | None, int | None]:
    if usage_raw is None:
        return None, None, None
    if not isinstance(usage_raw, dict):
        raise ModelProtocolError("usage 非 object")
    missing = _STANDARD_USAGE_KEYS - set(usage_raw.keys())
    if missing:
        raise ModelProtocolError(f"usage 缺少字段: {sorted(missing)}")
    prompt = _coerce_usage_int(usage_raw.get("prompt_tokens"), "prompt_tokens")
    completion = _coerce_usage_int(usage_raw.get("completion_tokens"), "completion_tokens")
    total = _coerce_usage_int(usage_raw.get("total_tokens"), "total_tokens")
    if prompt is None or completion is None or total is None:
        raise ModelProtocolError("usage 标准字段值为 None")
    return prompt, completion, total


def _coerce_usage_int(value: object, name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ModelProtocolError(f"usage.{name} 不允许 bool")
    if not isinstance(value, int):
        raise ModelProtocolError(f"usage.{name} 必须为 int")
    if value < 0:
        raise ModelProtocolError(f"usage.{name} 不能为负数: {value}")
    return value


# ── DeepSeekModelGateway ──


class DeepSeekModelGateway:
    """DeepSeek OpenAI-compatible ModelGateway — chat/completions + JSON mode。

    DeepSeek V4 Flash 使用标准 OpenAI 请求格式，无 thinking/reasoning_effort 字段。
    复用 _ZhipuHttpClient（Bearer auth 通用）。
    """

    def __init__(
        self,
        *,
        api_key: str,
        endpoint: str,
        model: str,
        max_tokens: int = 4096,
        timeout: float = 180.0,
        max_retries: int = 2,
        sleeper: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
        logger: logging.Logger | None = None,
        model_call_recorder: ModelCallRecorder | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("api_key 不能为空白")
        if not isinstance(endpoint, str) or not _HTTP_URL_RE.match(endpoint.strip()):
            raise ValueError(f"endpoint 必须为 http/https URL，实际: {endpoint!r}")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model 不能为空白")

        self._endpoint = endpoint.strip()
        self._model = model.strip()
        self._max_tokens = int(max_tokens)
        self._logger = logger
        self._clock = clock or time.monotonic
        self._recorder = model_call_recorder

        self._http = _ZhipuHttpClient(
            api_key=api_key.strip(),
            timeout=float(timeout),
            max_retries=int(max_retries),
            sleeper=sleeper,
        )

    @property
    def provider(self) -> str:
        return "deepseek"

    @property
    def model_name(self) -> str:
        return self._model

    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: Sequence[ModelMessage],
        output_schema: type[ModelOutputT],
        context: ModelCallContext,
    ) -> ModelOutputT:
        if not isinstance(role, ModelRole):
            raise ValidationError(f"role 必须为 ModelRole，实际: {type(role).__name__}")
        if not isinstance(context, ModelCallContext):
            raise ValidationError("context 必须为 ModelCallContext")
        if not isinstance(output_schema, type) or not issubclass(output_schema, BaseModel):
            raise ValidationError("output_schema 必须为 BaseModel 子类")
        if not messages:
            raise ValidationError("messages 不能为空")
        has_user = any(m.role == ModelMessageRole.USER for m in messages)
        if not has_user:
            raise ValidationError("messages 必须包含至少一条 USER 消息")

        t0 = self._clock()
        error_type: str | None = None
        pt: int | None = None
        ct: int | None = None
        tt: int | None = None

        # Retry once on truncation with higher max_tokens, and once on empty response
        retry_max_tokens = min(self._max_tokens * 2, 131072)
        empty_retried = False
        for attempt in range(3):  # 3 max: initial + length retry + empty retry
            mt = retry_max_tokens if attempt > 0 else self._max_tokens
            body = _build_request_body(
                model=self._model,
                messages=messages,
                output_schema=output_schema,
                max_tokens=mt,
            )
            try:
                resp_body = self._http.post(self._endpoint, body, "")
                content, finish_reason, pt, ct, tt = _parse_envelope(resp_body)
                if finish_reason == "length":
                    if attempt == 0:
                        continue  # retry with higher max_tokens
                    raise ModelOutputTruncatedError("模型输出超过长度限制，请重试或缩小需求范围")
                parsed_obj = _parse_json_object(content)
                result: ModelOutputT = _validate_schema(parsed_obj, output_schema)
                latency_ms = int((self._clock() - t0) * 1000.0)
                _log_call(
                    logger=self._logger,
                    status="succeeded",
                    context=context,
                    role=role,
                    model=self._model,
                    latency_ms=latency_ms,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    total_tokens=tt,
                    error_type=None,
                )
                self._record(
                    context, role, latency_ms, pt, ct, tt, ModelCallStatus.SUCCEEDED, True, None
                )
                return result
            except ModelEmptyResponseError as e:
                if not empty_retried:
                    empty_retried = True
                    if self._logger is not None:
                        self._logger.warning(
                            "Empty model response, retrying once. provider=%s model=%s error=%s",
                            self.provider,
                            self._model,
                            e,
                        )
                    continue  # controlled retry — same model, same params
                # Second empty response → definitive failure
                error_type = type(e).__name__
                latency_ms = int((self._clock() - t0) * 1000.0)
                _log_call(
                    logger=self._logger,
                    status="failed",
                    context=context,
                    role=role,
                    model=self._model,
                    latency_ms=latency_ms,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    total_tokens=tt,
                    error_type=error_type,
                )
                self._record(
                    context, role, latency_ms, pt, ct, tt, ModelCallStatus.FAILED, False, error_type
                )
                choices_raw = resp_body.get("choices", [])
                choices_len = len(choices_raw) if isinstance(choices_raw, list) else 0
                fr: str | None = None
                if choices_len > 0 and isinstance(choices_raw, list):
                    raw_choice = choices_raw[0]
                    if isinstance(raw_choice, dict):
                        raw_fr = raw_choice.get("finish_reason")
                        if isinstance(raw_fr, str):
                            fr = raw_fr
                raise ModelEmptyResponseError(
                    f"模型连续两次返回空 content（provider={self.provider}，"
                    f"model={self._model}，finish_reason={fr}，"
                    f"choices={choices_len}）"
                ) from e
            except (
                ModelProtocolError,
                ModelSchemaValidationError,
                ModelAuthenticationError,
                ModelConfigurationError,
                ModelRateLimitError,
                ModelTransientError,
                ModelGatewayError,
            ) as e:
                error_type = type(e).__name__
                latency_ms = int((self._clock() - t0) * 1000.0)
                _log_call(
                    logger=self._logger,
                    status="failed",
                    context=context,
                    role=role,
                    model=self._model,
                    latency_ms=latency_ms,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    total_tokens=tt,
                    error_type=error_type,
                )
                self._record(
                    context,
                    role,
                    latency_ms,
                    pt,
                    ct,
                    tt,
                    ModelCallStatus.FAILED,
                    isinstance(e, ModelSchemaValidationError),
                    error_type,
                )
                raise

        # Unreachable — all paths above return or raise
        raise ModelGatewayError("model call failed: no result produced")

    def _record(
        self,
        context: ModelCallContext,
        role: ModelRole,
        latency_ms: int,
        pt: int | None,
        ct: int | None,
        tt: int | None,
        status: ModelCallStatus,
        schema_valid: bool,
        error_type: str | None,
    ) -> None:
        if self._recorder is None:
            return
        try:
            mc = ModelCall(
                provider="deepseek",
                model=self._model,
                model_role=role,
                prompt_version=context.prompt_version or "",
                operation=context.operation,
                prompt_tokens=pt,
                completion_tokens=ct,
                total_tokens=tt,
                latency_ms=latency_ms,
                status=status,
                schema_valid=schema_valid,
                error_type=error_type,
                project_id=context.project_id,
            )
            self._recorder.record(mc)
        except Exception:
            pass

    def __repr__(self) -> str:
        return f"DeepSeekModelGateway(model={self._model!r})"


def _log_call(
    *,
    logger: logging.Logger | None,
    status: str,
    context: ModelCallContext,
    role: ModelRole,
    model: str,
    latency_ms: float,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None,
    error_type: str | None,
) -> None:
    if logger is None:
        return
    try:
        event = f"model_call_{status}"
        logger.log(
            logging.INFO if status == "succeeded" else logging.WARNING,
            event,
            extra={
                "event": event,
                "status": status,
                "trace_id": str(context.trace_id),
                "project_id": str(context.project_id) if context.project_id else None,
                "operation": context.operation,
                "prompt_version": context.prompt_version,
                "model_role": role.value,
                "provider": "deepseek",
                "model": model,
                "latency_ms": latency_ms,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "error_type": error_type,
            },
        )
    except Exception:
        pass
