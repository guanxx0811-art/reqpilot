"""Phase 3 B5 模型网关窄端口 + Phase 4 通用结构化生成端口。

QueryRewriteGateway 与 RerankGateway 是独立窄 Protocol（保持不变）。
ModelGateway 是 Phase 4 新增的通用结构化生成端口。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, TypeVar

from pydantic import BaseModel

from reqpilot.domain.modeling.types import ModelCallContext, ModelMessage, ModelRole
from reqpilot.domain.retrieval.model_types import RerankScore


class QueryRewriteGateway(Protocol):
    """Query Rewrite 窄端口——把原始查询重写为更有效的检索查询。

    不接收 project_id、不访问数据库、不返回供应商对象。
    """

    def rewrite_query(self, text: str) -> str:
        """返回 rewritten query str。

        空白或协议非法时抛项目错误（ModelGatewayError 子类）。
        """
        ...


class RerankGateway(Protocol):
    """独立 Rerank 窄端口——对候选文本重新评分。

    不接收 project/document UUID、不访问数据库、不返回 ScoredChunk。
    """

    def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        """对每个 document 返回一个 RerankScore，顺序通过 index 映射。

        空 documents 时 application 层不应调用本方法。
        协议非法、index 不一致时抛项目错误。
        """
        ...


# ------------------------------------------------------------------ #
# Phase 4：通用结构化生成端口
# ------------------------------------------------------------------ #

ModelOutputT = TypeVar("ModelOutputT", bound=BaseModel)


class ModelGateway(Protocol):
    """通用结构化生成端口——方法级泛型，同一个实例可处理多种 Pydantic schema。

    调用方通过 role（fast/standard/reasoning）声明推理预算，
    通过 output_schema 声明期望的 Pydantic 输出结构，
    返回类型由本次调用的 output_schema 决定。

    不包含：
    - streaming
    - tool/function calling
    - provider routing
    - temperature / max_tokens / thinking（由 role + infrastructure config 决定）
    - 自由文本生成（generate_text）
    """

    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: Sequence[ModelMessage],
        output_schema: type[ModelOutputT],
        context: ModelCallContext,
    ) -> ModelOutputT:
        """发送消息到模型，返回通过 output_schema 验证的实例。

        返回前必须执行 Pydantic 校验。校验失败抛 ModelSchemaValidationError。
        协议/网络错误抛 ModelGatewayError 子类。
        """
        ...
