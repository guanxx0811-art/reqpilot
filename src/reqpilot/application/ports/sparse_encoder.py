"""SparseEncoder Port：文本到稀疏向量的应用层接口。

不依赖 Qdrant、FastAPI、SQLAlchemy、模型供应商 SDK 或第三方 tokenizer。
"""

from __future__ import annotations

from typing import Protocol

from reqpilot.domain.retrieval import SparseVector


class SparseEncoder(Protocol):
    """将文本编码为 lexical SparseVector 的窄端口。

    文档编码与查询编码允许不同权重策略；实现必须为确定性、纯 Python，不调用外部 API。
    """

    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        """批量文档文本编码。

        - 输出数量必须与输入严格一致。
        - 顺序与输入一致。
        - 空列表返回空列表。
        - 单个文本无有效 token 时返回空 SparseVector。
        """
        ...

    def encode_query(self, text: str) -> SparseVector:
        """单条查询文本编码。

        - 无有效 token 时返回空 SparseVector。
        - 与 encode_documents 共享同一 term index 空间。
        """
        ...
