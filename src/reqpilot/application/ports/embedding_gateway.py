"""EmbeddingGateway Port：文本转向量的应用层接口。

不依赖 httpx、FastAPI、SQLAlchemy、Qdrant 或模型供应商 SDK。
"""

from __future__ import annotations

from typing import Protocol


class EmbeddingGateway(Protocol):
    """文本嵌入网关。"""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """把一批非空字符串转为向量。

        - 输入为空时直接返回空列表，不发送任何请求。
        - 返回向量数量必须与输入等长，顺序与输入一致。
        - 每个向量维度固定。
        - 数量或维度不符、HTTP/网络/解析错误均抛 EmbeddingError，不得静默截断。
        """
        ...
