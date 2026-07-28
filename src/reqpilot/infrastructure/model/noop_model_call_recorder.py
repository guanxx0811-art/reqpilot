"""NoopModelCallRecorder——默认 no-op 实现。"""

from __future__ import annotations

from reqpilot.domain.model_calls.entity import ModelCall


class NoopModelCallRecorder:
    def record(self, model_call: ModelCall) -> None:
        pass
