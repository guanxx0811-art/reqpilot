"""LexicalSparseEncoder：纯 Python 确定性 lexical sparse encoder。

- Unicode NFKC + casefold 标准化
- Latin/数字 token 提取
- Han 字符 unigram + adjacent bigram
- 稳定 BLAKE2s 32-bit term index（hashing vocabulary）
- 文档端 BM25 TF saturation（k1 可配置，b=0）
- 查询端唯一 term 权重 1.0
- 单次编码内 collision 检测

不依赖第三方 tokenizer、外部 API、数据库或 Qdrant。
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections.abc import Callable

from reqpilot.domain.errors import SparseEncodingError
from reqpilot.domain.retrieval import SparseVector

#: BLAKE2s person 常量，用于稳定 term hashing。
_TERM_HASH_PERSON = b"reqp-sv1"

#: Latin/数字 token 正则。
_LATIN_RE = re.compile(r"[a-z0-9]+")

#: Han 字符范围（CJK Unified Ideographs）。
_HAN_RE = re.compile(r"[一-鿿]+")


def _normalize(text: str) -> str:
    """NFKC + casefold。"""
    return unicodedata.normalize("NFKC", text).casefold()


def _extract_latin_tokens(normalized: str) -> list[str]:
    """从已标准化文本中提取 Latin/数字 token。"""
    return _LATIN_RE.findall(normalized)


def _extract_han_tokens(normalized: str) -> list[str]:
    """从已标准化文本中对 Han 连续片段生成 unigram + adjacent bigram。"""
    tokens: list[str] = []
    for segment in _HAN_RE.findall(normalized):
        chars = list(segment)
        tokens.extend(chars)
        for i in range(len(chars) - 1):
            tokens.append(chars[i] + chars[i + 1])
    return tokens


def _term_index(token: str) -> int:
    """BLAKE2s 32-bit 稳定 term index。

    同一 token 在任何进程、任何调用中产生相同 index；
    不依赖 PYTHONHASHSEED。
    """
    h = hashlib.blake2s(
        token.encode("utf-8"),
        digest_size=4,
        key=b"",
        person=_TERM_HASH_PERSON,
    )
    return int.from_bytes(h.digest(), "little")


def _check_collisions(
    term_indices: list[tuple[str, int]],
) -> None:
    """检测单次编码中不同 token 映射到同一 index 的 collision。"""
    seen: dict[int, str] = {}
    for token, idx in term_indices:
        existing = seen.get(idx)
        if existing is not None and existing != token:
            raise SparseEncodingError(
                f"term collision: '{token}' and '{existing}' both hash to index {idx}"
            )
        seen[idx] = token


def _aggregate(
    term_indices: list[tuple[str, int]],
    *,
    k1: float,
    is_query: bool,
) -> SparseVector:
    """对 term-index 对做 TF 聚合 → SparseVector。

    文档端：BM25 TF saturation: tf * (k1+1) / (tf+k1)
    查询端：唯一 term 权重 1.0
    """
    tf: dict[int, int] = {}
    order: list[int] = []
    for _, idx in term_indices:
        if idx not in tf:
            order.append(idx)
            tf[idx] = 0
        tf[idx] += 1

    indices: list[int] = []
    values: list[float] = []
    for idx in sorted(order):
        count = tf[idx]
        if is_query:
            weight = 1.0
        else:
            weight = count * (k1 + 1.0) / (count + k1)
        indices.append(idx)
        values.append(weight)

    return SparseVector(indices=tuple(indices), values=tuple(values))


class LexicalSparseEncoder:
    """纯 Python 确定性 lexical sparse encoder。

    使用 hashing vocabulary（BLAKE2s 32-bit），不持久化 term vocabulary。
    32-bit 哈希存在跨文档低概率 collision 风险；单次编码内 collision 被检测并抛错。
    当前 b=0（无文档长度归一化），Qdrant IDF modifier 负责 collection 级 IDF。
    """

    def __init__(self, *, k1: float = 1.2, _hasher: Callable[[str], int] | None = None) -> None:
        if not isinstance(k1, float | int) or isinstance(k1, bool):
            raise ValueError("k1 必须为数值")
        if not math.isfinite(float(k1)):
            raise ValueError("k1 必须为有限数值")
        if k1 <= 0:
            raise ValueError("k1 必须 > 0")
        self._k1 = float(k1)
        self._hasher = _hasher if _hasher is not None else _term_index

    @property
    def k1(self) -> float:
        return self._k1

    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        if not texts:
            return []
        result: list[SparseVector] = []
        for text in texts:
            result.append(self._encode(text, is_query=False))
        return result

    def encode_query(self, text: str) -> SparseVector:
        return self._encode(text, is_query=True)

    def _encode(self, text: str, *, is_query: bool) -> SparseVector:
        normalized = _normalize(text)
        latin = _extract_latin_tokens(normalized)
        han = _extract_han_tokens(normalized)
        all_tokens = latin + han
        if not all_tokens:
            return SparseVector(indices=(), values=())
        term_indices = [(t, self._hasher(t)) for t in all_tokens]
        _check_collisions(term_indices)
        return _aggregate(term_indices, k1=self._k1, is_query=is_query)
