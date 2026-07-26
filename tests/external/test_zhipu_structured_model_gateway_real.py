"""Phase 4 P4-B3 真实模型 smoke test 骨架。

仅当 REQPILOT_RUN_REAL_MODEL_TESTS=1 且 ZAI_API_KEY 非空时运行。
默认 skip，不纳入普通 CI gate。
使用正式 build_model_gateway() 构造，不硬编码角色参数。
"""

from __future__ import annotations

import os
from typing import Literal
from uuid import uuid4

import pytest
from pydantic import BaseModel, ConfigDict

from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from reqpilot.infrastructure.config import get_settings


class StructuredSmokeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ok"]


def _require_real_model() -> None:
    if os.environ.get("REQPILOT_RUN_REAL_MODEL_TESTS") != "1":
        pytest.skip("REQPILOT_RUN_REAL_MODEL_TESTS 不为 1")
    get_settings.cache_clear()
    settings = get_settings()
    if not settings.zai_api_key.strip():
        pytest.skip("ZAI_API_KEY 未配置")


@pytest.mark.real_model
def test_structured_smoke() -> None:
    """最小 structured output smoke test——使用正式 builder，只验证协议连通性。"""
    _require_real_model()

    from apps.api.dependencies import build_model_gateway

    gw = build_model_gateway()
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
