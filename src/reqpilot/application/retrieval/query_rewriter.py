"""QueryRewriter：纯 application service，依赖 QueryRewriteGateway。

不处理 fallback、不访问数据库。
"""

from __future__ import annotations

from reqpilot.application.ports.model_gateway import QueryRewriteGateway


class QueryRewriter:
    """将原始查询重写为更有效的检索查询。

    fallback 由 OrchestratedRetrievalService 协调，不在此处处理。
    """

    def __init__(self, gateway: QueryRewriteGateway) -> None:
        self._gateway = gateway

    def rewrite(self, text: str) -> str:
        """返回 rewritten query str。

        失败时抛出 ModelGatewayError 子类，由调用者决定 fail-open/fail-closed。
        """
        return self._gateway.rewrite_query(text)
