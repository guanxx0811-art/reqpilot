"""Phase 4 P4-B3 真实模型 smoke test 骨架。

仅当 REQPILOT_RUN_REAL_MODEL_TESTS=1 且 ZAI_API_KEY 非空时运行。
默认 skip，不纳入普通 CI gate。
"""

from __future__ import annotations

import os
from typing import Literal
from uuid import uuid4

import pytest
from pydantic import BaseModel, ConfigDict

from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from reqpilot.infrastructure.config import get_settings
from reqpilot.infrastructure.model.zhipu_model_gateway import (
    ZhipuModelGateway,
    ZhipuRoleParameters,
)


class StructuredSmokeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ok"]


def _require_real_model() -> None:
    if os.environ.get("REQPILOT_RUN_REAL_MODEL_TESTS") != "1":
        pytest.skip("REQPILOT_RUN_REAL_MODEL_TESTS 不为 1")
    settings = get_settings()
    if not settings.zai_api_key.strip():
        pytest.skip("ZAI_API_KEY 未配置")


def _build_gateway() -> ZhipuModelGateway:
    s = get_settings()
    return ZhipuModelGateway(
        api_key=s.zai_api_key,
        endpoint=s.zai_chat_endpoint,
        model=s.model_fast,
        role_parameters={
            ModelRole.FAST: ZhipuRoleParameters(
                thinking_type="disabled", reasoning_effort=None, max_tokens=1024
            ),
            ModelRole.STANDARD: ZhipuRoleParameters(
                thinking_type="enabled", reasoning_effort="high", max_tokens=4096
            ),
            ModelRole.REASONING: ZhipuRoleParameters(
                thinking_type="enabled", reasoning_effort="max", max_tokens=8192
            ),
        },
        timeout=s.model_timeout_seconds,
        max_retries=s.model_max_retries,
    )


@pytest.mark.real_model
def test_structured_smoke() -> None:
    """最小 structured output smoke test——不验证内容质量，仅验证协议连通性。"""
    _require_real_model()
    gw = _build_gateway()
    result = gw.generate_structured(
        role=ModelRole.FAST,
        messages=[ModelMessage(role=ModelMessageRole.USER, content='{"status":"ok"}')],
        output_schema=StructuredSmokeOutput,
        context=ModelCallContext(
            trace_id=uuid4(),
            operation="structured_smoke",
            prompt_version="p4-smoke-v1",
        ),
    )
    assert isinstance(result, StructuredSmokeOutput)
    assert result.status == "ok"
