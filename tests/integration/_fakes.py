"""集成测试用确定性 Fake，不调用外部 API。

FakeEmbeddingGateway：基于文本 SHA-256 生成固定维度确定性向量。
FakeSparseEncoder：确定性强 sparse encoder，仅供测试使用。
"""

from __future__ import annotations

import hashlib
import struct
from uuid import UUID, uuid5

from reqpilot.domain.errors import SparseEncodingError
from reqpilot.domain.retrieval import SparseVector

_SPARSE_NS = UUID("1e6a3c2d-8f01-4e5b-b9c7-0d3a5e8f1b24")


class FakeEmbeddingGateway:
    """确定性嵌入：相同文本恒定返回相同向量，维度固定为构造时指定的 dim。"""

    def __init__(self, dim: int = 1024) -> None:
        if dim <= 0:
            raise ValueError("dim 必须 > 0")
        self._dim = dim
        self.calls: list[tuple[str, list[str]]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(("embed", list(texts)))
        if not texts:
            return []
        out: list[list[float]] = []
        for text in texts:
            out.append(self._vector_for(text))
        return out

    def _vector_for(self, text: str) -> list[float]:
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        vals: list[float] = []
        counter = 0
        while len(vals) < self._dim:
            block = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
            for i in range(0, len(block), 4):
                if len(vals) >= self._dim:
                    break
                (u,) = struct.unpack("<I", block[i : i + 4])
                vals.append((u / 0xFFFFFFFF) * 2 - 1)
            counter += 1
        return vals


class FakeSparseEncoder:
    """确定性 fake sparse encoder：每个 token 生成一个 term index，权重固定。

    基于字符级简单 tokenization（字母数字 + 单 Han 字符），不依赖外部 API。
    提供调用记录与可控错误注入。
    """

    _TOKEN_NS = UUID("2f7b4d3e-9a01-5f6c-c0d8-1e4b6f9a2c35")

    def __init__(
        self,
        *,
        fail_on_encode: SparseEncodingError | None = None,
        empty_for_texts: set[int] | None = None,
    ) -> None:
        self._fail_on_encode = fail_on_encode
        self._empty_for_texts: set[int] = empty_for_texts or set()
        self.encode_query_calls: list[str] = []
        self.encode_documents_calls: list[list[str]] = []

    def _token_index(self, token: str) -> int:
        h = uuid5(self._TOKEN_NS, token)
        return h.int & 0x7FFFFFFF

    def _tokenize(self, text: str) -> list[str]:
        tokens: list[str] = []
        buf = ""
        for ch in text.casefold():
            if ch.isalnum():
                buf += ch
            else:
                if buf:
                    tokens.append(buf)
                    buf = ""
                if "一" <= ch <= "鿿":
                    tokens.append(ch)
        if buf:
            tokens.append(buf)
        return tokens

    def encode_query(self, text: str) -> SparseVector:
        self.encode_query_calls.append(text)
        if self._fail_on_encode is not None:
            raise self._fail_on_encode
        return self._encode(text, is_query=True)

    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        self.encode_documents_calls.append(list(texts))
        if self._fail_on_encode is not None:
            raise self._fail_on_encode
        if not texts:
            return []
        result: list[SparseVector] = []
        for i, text in enumerate(texts):
            if i in self._empty_for_texts:
                result.append(SparseVector(indices=[], values=[]))
            else:
                result.append(self._encode(text, is_query=False))
        return result

    def _encode(self, text: str, *, is_query: bool) -> SparseVector:
        tokens = self._tokenize(text)
        if not tokens:
            return SparseVector(indices=[], values=[])
        tf: dict[int, int] = {}
        order: list[int] = []
        for t in tokens:
            idx = self._token_index(t)
            if idx not in tf:
                order.append(idx)
                tf[idx] = 0
            tf[idx] += 1
        indices = sorted(tf)
        values: list[float] = []
        for idx in indices:
            count = tf[idx]
            if is_query:
                w = 1.0
            else:
                w = count * 2.2 / (count + 1.2)
            values.append(w)
        return SparseVector(indices=indices, values=values)
