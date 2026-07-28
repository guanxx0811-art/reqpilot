"""Phase 4 P4-B2 智谱 Structured Generation Adapter。

实现 ModelGateway Protocol，使用 chat/completions + JSON mode + Pydantic 校验。
复用 _ZhipuHttpClient（不重写 HTTP/retry）。
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from reqpilot.application.ports.model_call_recorder import ModelCallRecorder
from reqpilot.domain.enums import ModelCallStatus
from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelGatewayError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelSchemaValidationError,
    ModelTransientError,
    ValidationError,
)
from reqpilot.domain.model_calls.entity import ModelCall
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from reqpilot.infrastructure.model._zhipu_http import _ZhipuHttpClient

# ------------------------------------------------------------------ #
# Role Parameters
# ------------------------------------------------------------------ #

_HTTP_URL_RE = re.compile(r"^https?://[^\s]+$")
_VALID_REASONING_EFFORT = frozenset({"high", "max"})
_KNOWN_ROLES = frozenset({ModelRole.FAST, ModelRole.STANDARD, ModelRole.REASONING})

ModelOutputT = TypeVar("ModelOutputT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class ZhipuRoleParameters:
    """单个逻辑角色的 provider 参数。

    仅控制智谱 API 的 thinking type、reasoning_effort 和 max_tokens。
    不保存 model、endpoint、API key。
    """

    thinking_type: Literal["enabled", "disabled"]
    reasoning_effort: Literal["high", "max"] | None
    max_tokens: int

    def __post_init__(self) -> None:
        if self.thinking_type not in ("enabled", "disabled"):
            raise ValueError(f"thinking_type 必须为 enabled/disabled，实际: {self.thinking_type!r}")
        if isinstance(self.max_tokens, bool):
            raise ValueError("max_tokens 不允许 bool")
        if not isinstance(self.max_tokens, int):
            raise ValueError(f"max_tokens 必须为 int，实际: {type(self.max_tokens).__name__}")
        if not (1 <= self.max_tokens <= 131072):
            raise ValueError(f"max_tokens 必须在 1..131072，实际: {self.max_tokens}")

        if self.thinking_type == "disabled":
            if self.reasoning_effort is not None:
                raise ValueError("thinking_type=disabled 时 reasoning_effort 必须为 None")
        else:  # enabled
            if self.reasoning_effort is None:
                raise ValueError("thinking_type=enabled 时 reasoning_effort 不能为 None")
            if self.reasoning_effort not in _VALID_REASONING_EFFORT:
                raise ValueError(
                    f"reasoning_effort 必须为 high/max，实际: {self.reasoning_effort!r}"
                )


def _validate_role_parameters(
    role_parameters: Mapping[ModelRole, ZhipuRoleParameters],
) -> None:
    """确保恰好覆盖 FAST/STANDARD/REASONING 三个角色。"""
    if not isinstance(role_parameters, Mapping):
        raise ValueError("role_parameters 必须为 Mapping")
    keys = set(role_parameters.keys())
    if keys != _KNOWN_ROLES:
        missing = _KNOWN_ROLES - keys
        extra = keys - _KNOWN_ROLES
        msg_parts: list[str] = []
        if missing:
            msg_parts.append(f"缺少: {sorted(str(r) for r in missing)}")
        if extra:
            msg_parts.append(f"额外: {sorted(str(r) for r in extra)}")
        raise ValueError(
            "role_parameters 必须恰好覆盖 FAST/STANDARD/REASONING，" + "；".join(msg_parts)
        )
    for v in role_parameters.values():
        if not isinstance(v, ZhipuRoleParameters):
            raise ValueError(
                f"role_parameters 值必须为 ZhipuRoleParameters，实际: {type(v).__name__}"
            )


# ------------------------------------------------------------------ #
# Schema Injection System Prompt
# ------------------------------------------------------------------ #


def _build_schema_instruction(schema: type[BaseModel]) -> str:
    """生成注入到 provider messages 首位的系统指令。"""
    json_schema = json.dumps(schema.model_json_schema(), ensure_ascii=False, sort_keys=True)
    return (
        "You MUST return exactly one JSON object matching the schema below. "
        "Do NOT output markdown code fences, backticks, or any text before/after "
        "the JSON. Do NOT add fields outside the schema.\n\n"
        f"Schema:\n{json_schema}\n\n"
        "Output only the JSON object. No explanation, no markdown."
    )


# ------------------------------------------------------------------ #
# Provider Message Building
# ------------------------------------------------------------------ #


def _build_provider_messages(
    messages: Sequence[ModelMessage],
    output_schema: type[BaseModel],
) -> list[dict[str, str]]:
    """构建发送给智谱 API 的消息列表。

    在最前面注入一条 system 消息包含 schema 指令，然后按调用方顺序追加。
    不修改传入的 messages。
    """
    provider: list[dict[str, str]] = []
    provider.append({"role": "system", "content": _build_schema_instruction(output_schema)})
    for msg in messages:
        provider.append({"role": msg.role.value, "content": msg.content})
    return provider


# ------------------------------------------------------------------ #
# Request Body
# ------------------------------------------------------------------ #


def _build_request_body(
    *,
    model: str,
    messages: Sequence[ModelMessage],
    output_schema: type[BaseModel],
    params: ZhipuRoleParameters,
) -> dict[str, object]:
    """构建完整的 chat/completions 请求体。

    不包含 ModelCallContext 的任何字段——context 仅用于本地日志。
    """
    thinking: dict[str, str] = {"type": params.thinking_type}
    body: dict[str, object] = {
        "model": model,
        "messages": _build_provider_messages(messages, output_schema),
        "response_format": {"type": "json_object"},
        "stream": False,
        "do_sample": False,
        "max_tokens": params.max_tokens,
        "thinking": thinking,
    }
    if params.thinking_type == "enabled":
        body["reasoning_effort"] = params.reasoning_effort
    return body


# ------------------------------------------------------------------ #
# Response Parsing
# ------------------------------------------------------------------ #


def _parse_envelope(
    body: dict[str, object],
) -> tuple[str, int | None, int | None, int | None]:
    """从 chat/completions 响应中提取 content 与 usage token。

    所有结构级别错误 → ModelProtocolError。
    """
    choices = body.get("choices")
    if not isinstance(choices, list):
        raise ModelProtocolError("chat completion choices 缺失或非列表")
    if len(choices) != 1:
        raise ModelProtocolError(f"choices 长度必须为 1，实际: {len(choices)}")
    choice = choices[0]
    if not isinstance(choice, dict):
        raise ModelProtocolError("chat completion choice 格式错误")

    finish_reason = choice.get("finish_reason")
    if finish_reason != "stop":
        raise ModelProtocolError(f"finish_reason 必须为 stop，实际: {finish_reason!r}")

    msg = choice.get("message")
    if not isinstance(msg, dict):
        raise ModelProtocolError("chat completion message 缺失或格式错误")
    content = msg.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ModelProtocolError("chat completion content 缺失、非 str 或空白")

    prompt_tokens, completion_tokens, total_tokens = _parse_usage(body.get("usage"))
    return content, prompt_tokens, completion_tokens, total_tokens


def _parse_json_object(content: str) -> dict[str, object]:
    """将 content 解析为 JSON object。非 JSON 或非 object → ModelProtocolError。"""
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise ModelProtocolError("chat completion content 非合法 JSON") from None
    if not isinstance(parsed, dict):
        raise ModelProtocolError("chat completion content JSON 不是 object")
    return parsed


# ------------------------------------------------------------------ #
# Schema Validation (method-level generic)
# ------------------------------------------------------------------ #


def _validate_schema(  # noqa: UP047
    parsed: dict[str, object],
    output_schema: type[ModelOutputT],
) -> ModelOutputT:
    """使用 output_schema 校验解析后的 JSON object。

    仅捕获 pydantic.ValidationError 并映射为 ModelSchemaValidationError。
    其他异常（如 TypeError、AttributeError）按程序错误向上传播。
    """
    try:
        return output_schema.model_validate(parsed)
    except PydanticValidationError as exc:
        err_count = exc.error_count()
        raise ModelSchemaValidationError(
            f"structured output 不符合 schema {output_schema.__name__} ({err_count} 个校验错误)"
        ) from exc


# ------------------------------------------------------------------ #
# Usage
# ------------------------------------------------------------------ #

_STANDARD_USAGE_KEYS = frozenset({"prompt_tokens", "completion_tokens", "total_tokens"})


def _parse_usage(
    usage_raw: object,
) -> tuple[int | None, int | None, int | None]:
    """解析智谱 usage 字段。缺失 → 全 None；格式损坏 → ModelProtocolError。

    允许供应商返回额外字段（如 details 扩展），额外字段忽略。
    """
    if usage_raw is None:
        return None, None, None
    if not isinstance(usage_raw, dict):
        raise ModelProtocolError("usage 非 object")

    # 三个标准字段必须存在
    missing = _STANDARD_USAGE_KEYS - set(usage_raw.keys())
    if missing:
        raise ModelProtocolError(f"usage 缺少字段: {sorted(missing)}")

    prompt = _coerce_usage_int(usage_raw.get("prompt_tokens"), "prompt_tokens")
    completion = _coerce_usage_int(usage_raw.get("completion_tokens"), "completion_tokens")
    total = _coerce_usage_int(usage_raw.get("total_tokens"), "total_tokens")

    if prompt is None or completion is None or total is None:
        raise ModelProtocolError("usage 标准字段值为 None")

    if total < prompt or total < completion:
        raise ModelProtocolError("total_tokens 小于 prompt_tokens 或 completion_tokens")
    if total != prompt + completion:
        raise ModelProtocolError("total_tokens 不等于 prompt_tokens + completion_tokens")
    return prompt, completion, total


def _coerce_usage_int(value: object, name: str) -> int | None:
    """校验 usage token 为严格非负 int，拒绝 bool。"""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ModelProtocolError(f"usage.{name} 不允许 bool")
    if not isinstance(value, int):
        raise ModelProtocolError(f"usage.{name} 必须为 int")
    if value < 0:
        raise ModelProtocolError(f"usage.{name} 不能为负数: {value}")
    return value


# ------------------------------------------------------------------ #
# Logging
# ------------------------------------------------------------------ #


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
    """脱敏结构化日志——不含消息、schema、content、API key、异常文本。"""
    if logger is None:
        return
    try:
        event = f"model_call_{status}"
        level = logging.INFO if status == "succeeded" else logging.WARNING
        logger.log(
            level,
            event,
            extra={
                "event": event,
                "status": status,
                "trace_id": str(context.trace_id),
                "project_id": str(context.project_id) if context.project_id else None,
                "operation": context.operation,
                "prompt_version": context.prompt_version,
                "model_role": role.value,
                "provider": "zhipu",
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


# ------------------------------------------------------------------ #
# ZhipuModelGateway
# ------------------------------------------------------------------ #


class ZhipuModelGateway:
    """智谱 ModelGateway 实现——chat/completions + JSON mode。

    构造时不联网；复用 _ZhipuHttpClient 处理 HTTP/retry/错误映射。
    ModelCallContext 仅用于本地日志，不发送给供应商。
    """

    def __init__(
        self,
        *,
        api_key: str,
        endpoint: str,
        model: str,
        role_parameters: Mapping[ModelRole, ZhipuRoleParameters],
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
        if isinstance(timeout, bool) or not isinstance(timeout, int | float) or timeout <= 0:
            raise ValueError("timeout 必须 > 0")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries 必须 >= 0 且非 bool")
        _validate_role_parameters(role_parameters)

        self._endpoint = endpoint.strip()
        self._model = model.strip()
        self._role_parameters = dict(role_parameters)
        self._logger = logger
        self._clock = clock or time.monotonic
        self._recorder = model_call_recorder

        self._http = _ZhipuHttpClient(
            api_key=api_key.strip(),
            timeout=float(timeout),
            max_retries=max_retries,
            sleeper=sleeper,
        )

    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: Sequence[ModelMessage],
        output_schema: type[ModelOutputT],
        context: ModelCallContext,
    ) -> ModelOutputT:
        # --- 输入校验（本地，不联网，不记 model_call 事件）---
        if not isinstance(role, ModelRole):
            raise ValidationError(f"role 必须为 ModelRole，实际: {type(role).__name__}")
        if not isinstance(context, ModelCallContext):
            raise ValidationError(
                f"context 必须为 ModelCallContext，实际: {type(context).__name__}"
            )
        if not isinstance(output_schema, type) or not issubclass(output_schema, BaseModel):
            raise ValidationError(f"output_schema 必须为 BaseModel 子类，实际: {output_schema!r}")
        if not messages:
            raise ValidationError("messages 不能为空")
        has_user = False
        for i, m in enumerate(messages):
            if not isinstance(m, ModelMessage):
                raise ValidationError(f"messages[{i}] 必须为 ModelMessage")
            if m.role == ModelMessageRole.USER:
                has_user = True
        if not has_user:
            raise ValidationError("messages 必须包含至少一条 USER 消息")

        params = self._role_parameters[role]
        body = _build_request_body(
            model=self._model,
            messages=messages,
            output_schema=output_schema,
            params=params,
        )

        # --- 供应商调用 + 解析 + 校验 + 日志 ---
        t0 = self._clock()
        error_type: str | None = None
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        total_tokens: int | None = None
        try:
            resp_body = self._http.post(self._endpoint, body, "")
            content, prompt_tokens, completion_tokens, total_tokens = _parse_envelope(resp_body)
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
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                error_type=None,
            )
            self._record_call(
                context=context,
                role=role,
                latency_ms=latency_ms,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                error_type=None,
            )
            return result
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
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                error_type=error_type,
            )
            self._record_call(
                context=context,
                role=role,
                latency_ms=latency_ms,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                status=ModelCallStatus.FAILED,
                schema_valid=isinstance(e, ModelSchemaValidationError),
                error_type=error_type,
            )
            raise

    def _record_call(
        self,
        *,
        context: ModelCallContext,
        role: ModelRole,
        latency_ms: int,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        total_tokens: int | None,
        status: ModelCallStatus,
        schema_valid: bool,
        error_type: str | None,
    ) -> None:
        """脱敏记录模型调用。recorder 为 None 则跳过；失败不影响业务。"""
        if self._recorder is None:
            return
        try:
            mc = ModelCall(
                provider="zhipu",
                model=self._model,
                model_role=role,
                prompt_version=context.prompt_version or "",
                operation=context.operation,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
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
        return (
            f"ZhipuModelGateway(model={self._model!r}, roles={set(self._role_parameters.keys())})"
        )
