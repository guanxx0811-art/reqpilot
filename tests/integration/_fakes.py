"""集成测试用确定性 Fake，不调用外部 API。

FakeEmbeddingGateway：基于文本 SHA-256 生成固定维度确定性向量，
不依赖网络、不调用真实 embedding-3，仅供集成测试使用。
"""

from __future__ import annotations

import hashlib
import struct


class FakeEmbeddingGateway:
    """确定性嵌入：相同文本恒定返回相同向量，维度固定为构造时指定的 dim。"""

    def __init__(self, dim: int = 1024) -> None:
        if dim <= 0:
            raise ValueError("dim 必须 > 0")
        self._dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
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
