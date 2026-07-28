"""ModelCall 领域实体——不可变、脱敏的模型调用观测记录。

不属于业务结果事务，是独立的观测记录。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reqpilot.domain.enums import ModelCallStatus
from reqpilot.domain.issues.entity import _assert_timezone_aware
from reqpilot.domain.modeling import ModelRole

_PROVIDER_MAX_LEN = 64
_MODEL_MAX_LEN = 128
_PROMPT_VERSION_MAX_LEN = 64
_OPERATION_MAX_LEN = 128
_ERROR_TYPE_MAX_LEN = 128


def _validate_non_blank(value: str, field_name: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} 不能为空白")
    v = value.strip()
    if len(v) > max_len:
        raise ValueError(f"{field_name} 最大 {max_len} chars，实际: {len(v)}")
    return v


def _validate_optional_non_negative(value: int | None, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field_name} 不允许 bool")
    if not isinstance(value, int):
        raise ValueError(f"{field_name} 必须为 int")
    if value < 0:
        raise ValueError(f"{field_name} 必须 >= 0，实际: {value}")
    return value


@dataclass(frozen=True, slots=True)
class ModelCall:
    """不可变、脱敏的模型调用观测记录。

    允许：
    - provider / model / model_role / prompt_version / operation
    - token counts / latency / status / schema_valid / error_type
    - project_id / review_run_id / workflow_execution_id（均为可选）

    禁止：
    - API key / Authorization header
    - 原始 Prompt / 原始模型响应
    - Evidence 文本全文
    - processing token / lease token
    - 异常 message 中的敏感数据
    """

    provider: str
    model: str
    model_role: ModelRole
    prompt_version: str
    operation: str
    status: ModelCallStatus
    schema_valid: bool
    latency_ms: int
    id: UUID = field(default_factory=uuid4)
    project_id: UUID | None = None
    review_run_id: UUID | None = None
    workflow_execution_id: UUID | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    error_type: str | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("id 必须为 UUID")

        # required strings
        object.__setattr__(
            self, "provider", _validate_non_blank(self.provider, "provider", _PROVIDER_MAX_LEN)
        )
        object.__setattr__(self, "model", _validate_non_blank(self.model, "model", _MODEL_MAX_LEN))
        if not isinstance(self.model_role, ModelRole):
            raise ValueError(f"model_role 必须为 ModelRole，实际: {type(self.model_role).__name__}")
        object.__setattr__(
            self,
            "prompt_version",
            _validate_non_blank(self.prompt_version, "prompt_version", _PROMPT_VERSION_MAX_LEN),
        )
        object.__setattr__(
            self, "operation", _validate_non_blank(self.operation, "operation", _OPERATION_MAX_LEN)
        )

        if not isinstance(self.status, ModelCallStatus):
            raise ValueError(f"status 必须为 ModelCallStatus，实际: {type(self.status).__name__}")

        if not isinstance(self.schema_valid, bool):
            raise ValueError("schema_valid 必须为 bool")

        # latency_ms
        if isinstance(self.latency_ms, bool):
            raise ValueError("latency_ms 不允许 bool")
        if not isinstance(self.latency_ms, int):
            raise ValueError("latency_ms 必须为 int")
        if self.latency_ms < 0:
            raise ValueError(f"latency_ms 必须 >= 0，实际: {self.latency_ms}")

        # optional IDs
        if self.project_id is not None and not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID 或 None")
        if self.review_run_id is not None and not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID 或 None")
        if self.workflow_execution_id is not None and not isinstance(
            self.workflow_execution_id, UUID
        ):
            raise ValueError("workflow_execution_id 必须为 UUID 或 None")

        # token counts
        object.__setattr__(
            self,
            "prompt_tokens",
            _validate_optional_non_negative(self.prompt_tokens, "prompt_tokens"),
        )
        object.__setattr__(
            self,
            "completion_tokens",
            _validate_optional_non_negative(self.completion_tokens, "completion_tokens"),
        )
        object.__setattr__(
            self, "total_tokens", _validate_optional_non_negative(self.total_tokens, "total_tokens")
        )

        # status ↔ error_type consistency
        if self.status is ModelCallStatus.SUCCEEDED:
            if self.error_type is not None:
                raise ValueError("SUCCEEDED 状态 error_type 必须为 None")
        else:  # FAILED
            if not isinstance(self.error_type, str) or not self.error_type.strip():
                raise ValueError("FAILED 状态 error_type 必须为非空安全代码")
            et = self.error_type.strip()
            if len(et) > _ERROR_TYPE_MAX_LEN:
                raise ValueError(f"error_type 最大 {_ERROR_TYPE_MAX_LEN} chars")
            object.__setattr__(self, "error_type", et)

        # timezone
        _assert_timezone_aware(self.created_at, "created_at")
