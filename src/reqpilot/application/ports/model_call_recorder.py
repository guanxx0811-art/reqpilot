"""ModelCallRecorder——脱敏模型调用观测记录端口。"""

from __future__ import annotations

from typing import Protocol

from reqpilot.domain.model_calls.entity import ModelCall


class ModelCallRecorder(Protocol):
    """模型调用记录端口。实现方负责脱敏持久化。

    记录失败不得影响业务调用。
    """

    def record(self, model_call: ModelCall) -> None:
        """持久化一条脱敏模型调用记录。

        成功和失败均记录。不得抛出异常影响业务流。
        """
        ...
