"""Phase 3 B5 模型网关窄端口。

QueryRewriteGateway 与 RerankGateway 是独立窄 Protocol。
基础设施可由一个类同时实现两者，但 application service 按窄端口注入。
"""

from __future__ import annotations

from typing import Protocol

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
