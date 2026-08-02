"""Skill Executor——通过 Model Gateway 执行 Skill。

10B1-A 仅使用 fake/stub ModelGateway。
后续批次替换为真实 ModelGateway 后无需修改本类。
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel

from reqpilot.ai.skills.registry import SkillRegistry
from reqpilot.application.ports.model_gateway import ModelGateway
from reqpilot.domain.enums import SkillRunStatus
from reqpilot.domain.modeling import (
    ModelCallContext,
    ModelMessage,
    ModelMessageRole,
)


@dataclass
class SkillExecutionRequest:
    """一次 Skill 执行请求。"""

    skill_name: str
    skill_version: str
    session_id: UUID
    request_id: UUID
    generation_intent_id: UUID
    input_payload: BaseModel


@dataclass
class SkillExecutionResult:
    """一次 Skill 执行结果。"""

    skill_name: str
    skill_version: str
    task_id: UUID
    status: SkillRunStatus
    output_payload: BaseModel | None
    model_provider: str
    model_name: str
    error: str | None


class SkillExecutor:
    """Skill 执行器——通过 Model Gateway 调用模型。

    在 10B1-A 仅使用 fake/stub ModelGateway。
    后续批次替换为真实 ModelGateway 后无需修改本类。
    """

    def __init__(self, registry: SkillRegistry, gateway: ModelGateway) -> None:
        self._registry = registry
        self._gateway = gateway

    def execute(self, request: SkillExecutionRequest) -> SkillExecutionResult:
        """执行一次 Skill 调用。"""
        # 1. 验证 Skill 已注册
        skill_def = self._registry.get(request.skill_name)

        # 2. 构建 ModelMessage
        model_messages = [
            ModelMessage(
                role=ModelMessageRole.USER,
                content=str(request.input_payload.model_dump()),
            )
        ]

        # 3. 构建 ModelCallContext
        context = ModelCallContext(
            trace_id=request.request_id,
            operation=request.skill_name,
            prompt_version=skill_def.version,
        )

        # 4. 通过 ModelGateway 执行
        gw_class = type(self._gateway).__name__
        model_name = str(getattr(self._gateway, '_model', 'unknown'))
        model_provider = (
            "deepseek" if "DeepSeek" in gw_class
            else "zhipu" if "Zhipu" in gw_class
            else "fake" if "Fake" in gw_class
            else gw_class
        )
        try:
            output = self._gateway.generate_structured(
                role=skill_def.model_role,
                messages=model_messages,
                output_schema=skill_def.output_schema,
                context=context,
            )
            return SkillExecutionResult(
                skill_name=request.skill_name,
                skill_version=request.skill_version,
                task_id=UUID(str(getattr(output, "task_id", request.generation_intent_id))),
                status=SkillRunStatus.SUCCEEDED,
                output_payload=output,
                model_provider=model_provider,
                model_name=model_name,
                error=None,
            )
        except Exception as exc:
            return SkillExecutionResult(
                skill_name=request.skill_name,
                skill_version=request.skill_version,
                task_id=request.generation_intent_id,
                status=SkillRunStatus.FAILED,
                output_payload=None,
                model_provider=model_provider,
                model_name=model_name,
                error=str(exc),
            )
