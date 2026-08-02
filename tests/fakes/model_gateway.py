"""Phase 4 测试专用 FakeModelGateway。

确定性、不访问网络、不读取配置。
仅放测试代码，不作为 production wiring。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

from pydantic import BaseModel

from reqpilot.domain.errors import ModelSchemaValidationError
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelRole

FakeOutputT = TypeVar("FakeOutputT", bound=BaseModel)


class FakeModelGateway:
    """确定性 fake ModelGateway——记录每次调用参数，返回预配置结果。

    必须：
    - 实现 ModelGateway Protocol（方法级泛型）。
    - 记录每次调用的 role、messages、output_schema、context。
    - 可返回预配置 Pydantic 实例。
    - 可抛预配置错误。
    - 返回前验证结果确实是 requested output_schema 的实例。
    - 类型不匹配时抛 ModelSchemaValidationError。
    - 不访问网络、不读取 Settings。
    """

    def __init__(
        self,
        *,
        result: BaseModel | None = None,
        error: Exception | None = None,
        provider: str = "fake",
        model: str = "fake-test-model",
    ) -> None:
        self._result = result
        self._error = error
        self._provider = provider
        self._model = model
        self.calls: list[dict[str, object]] = []
        """每次调用的 (role, messages, output_schema, context) 记录。"""

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def model_name(self) -> str:
        return self._model

    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: Sequence[ModelMessage],
        output_schema: type[FakeOutputT],
        context: ModelCallContext,
    ) -> FakeOutputT:
        # 记录调用
        self.calls.append(
            {
                "role": role,
                "messages": list(messages),
                "output_schema": output_schema,
                "context": context,
            }
        )

        # 拒绝空 messages
        if not messages:
            raise ValueError("messages 不能为空")

        # 预配置错误优先
        if self._error is not None:
            raise self._error

        # 返回预配置结果
        if self._result is None:
            raise RuntimeError("FakeModelGateway 未配置 result")

        # 类型不匹配校验
        if not isinstance(self._result, output_schema):
            raise ModelSchemaValidationError(
                f"FakeModelGateway 预配置 result 类型 {type(self._result).__name__} "
                f"与请求的 output_schema {output_schema.__name__} 不匹配"
            )

        # isinstance 校验后 mypy 已能推断 _result 符合 output_schema。
        return self._result
