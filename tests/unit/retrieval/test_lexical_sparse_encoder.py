"""LexicalSparseEncoder 单元测试。"""

from __future__ import annotations

import math

import pytest

from reqpilot.domain.errors import SparseEncodingError
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import (
    LexicalSparseEncoder,
    _normalize,
    _term_index,
)


def _encoder(**kw: object) -> LexicalSparseEncoder:
    return LexicalSparseEncoder(**kw)  # type: ignore[arg-type]


# --- normalization ---


def test_nfkc_fullwidth() -> None:
    assert "ab1" in _normalize("ＡＢ１")


def test_casefold() -> None:
    assert _normalize("ReqPilot") == "reqpilot"


# --- token extraction ---


def test_latin_tokens() -> None:
    sv = _encoder().encode_query("hello world test123")
    assert not sv.is_empty


def test_digits_in_token() -> None:
    sv = _encoder().encode_query("v2 api99")
    assert not sv.is_empty


def test_han_unigram() -> None:
    sv = _encoder().encode_query("需求分析")
    assert not sv.is_empty


def test_han_bigram() -> None:
    sv = _encoder().encode_query("需求分析设计")
    assert not sv.is_empty


def test_punctuation_ignored() -> None:
    sv = _encoder().encode_query("!!!???...,;;;")
    assert sv.is_empty


def test_blank_text_empty() -> None:
    assert _encoder().encode_query("   ").is_empty


def test_empty_batch() -> None:
    assert _encoder().encode_documents([]) == []


def test_batch_same_length() -> None:
    out = _encoder().encode_documents(["a b", "c d"])
    assert len(out) == 2


# --- term index stability ---


def test_same_token_same_index() -> None:
    idx1 = _term_index("hello")
    idx2 = _term_index("hello")
    assert idx1 == idx2


def test_different_token_different_index() -> None:
    assert _term_index("hello") != _term_index("world")


def test_indices_sorted_ascending() -> None:
    sv = _encoder().encode_query("c b a")
    assert list(sv.indices) == sorted(sv.indices)


def test_indices_unique() -> None:
    sv = _encoder().encode_query("a a a")
    assert len(sv.indices) == len(set(sv.indices))


# --- document TF saturation ---


def test_doc_bm25_tf_formula() -> None:
    enc = _encoder(k1=1.2)
    sv = enc.encode_documents(["hello hello hello"])[0]
    # tf=3, k1=1.2 → weight = 3*(1.2+1)/(3+1.2) = 3*2.2/4.2 ≈ 1.5714
    assert len(sv.values) == 1
    assert sv.values[0] == pytest.approx(3 * 2.2 / 4.2)


def test_doc_order_independent() -> None:
    enc = _encoder()
    sv1 = enc.encode_documents(["b a b"])[0]
    sv2 = enc.encode_documents(["a b b"])[0]
    # Same term frequencies → same result regardless of token order
    assert sv1 == sv2


def test_query_weight_is_one() -> None:
    sv = _encoder().encode_query("hello hello hello")
    assert sv.values[0] == 1.0


def test_query_unique_terms() -> None:
    sv = _encoder().encode_query("hello hello world")
    assert len(sv.indices) == 2


# --- k1 validation ---


def test_invalid_k1_zero() -> None:
    with pytest.raises(ValueError):
        LexicalSparseEncoder(k1=0)


def test_invalid_k1_negative() -> None:
    with pytest.raises(ValueError):
        LexicalSparseEncoder(k1=-1.0)


def test_invalid_k1_bool() -> None:
    with pytest.raises(ValueError):
        LexicalSparseEncoder(k1=True)  # type: ignore[arg-type]


def test_invalid_k1_nan() -> None:
    with pytest.raises(ValueError):
        LexicalSparseEncoder(k1=math.nan)


def test_invalid_k1_inf() -> None:
    with pytest.raises(ValueError):
        LexicalSparseEncoder(k1=math.inf)


# --- collision detection ---


def test_collision_detected() -> None:
    """构造两个 token 映射到同一 index 的场景——通过 BLAKE2s 不应自然发生，
    但 collision 检测逻辑应被测试。此处测试正常路径无 collision。"""
    sv = _encoder().encode_query("hello world")
    assert len(sv.indices) == 2


# --- empty document in batch ---


def test_empty_document_in_batch() -> None:
    out = _encoder().encode_documents(["", "hello"])
    assert out[0].is_empty
    assert not out[1].is_empty


def test_pure_punctuation_document() -> None:
    out = _encoder().encode_documents(["???", "hello"])
    assert out[0].is_empty
    assert not out[1].is_empty


# --- Phase 3 加固：跨进程稳定性 ---

_SP_TEXTS = [
    "ReqPilot V2",
    "需求分析",
    "hello hello world",
]


@pytest.mark.parametrize("text", _SP_TEXTS)
def test_query_cross_process_stable(text: str) -> None:
    """同一文本在不同 PYTHONHASHSEED 进程中产生相同 sparse vector。"""
    import subprocess
    import sys

    code = (
        "from reqpilot.infrastructure.retrieval.lexical_sparse_encoder "
        "import LexicalSparseEncoder; "
        "enc = LexicalSparseEncoder(); "
        f"sv = enc.encode_query({text!r}); "
        "print(repr((tuple(sv.indices), tuple(sv.values))))"
    )
    env = {"PYTHONHASHSEED": "12345"}
    r1 = subprocess.check_output(
        [sys.executable, "-c", code], env={**__import__("os").environ, **env}, text=True
    )
    env2 = {"PYTHONHASHSEED": "67890"}
    r2 = subprocess.check_output(
        [sys.executable, "-c", code], env={**__import__("os").environ, **env2}, text=True
    )
    assert r1.strip() == r2.strip()


@pytest.mark.parametrize("text", _SP_TEXTS)
def test_document_cross_process_stable(text: str) -> None:
    """同一文档文本在不同进程产生相同 sparse vector。"""
    import subprocess
    import sys

    code = (
        "from reqpilot.infrastructure.retrieval.lexical_sparse_encoder "
        "import LexicalSparseEncoder; "
        "enc = LexicalSparseEncoder(); "
        f"sv = enc.encode_documents([{text!r}])[0]; "
        "print(repr((tuple(sv.indices), tuple(sv.values))))"
    )
    env = {"PYTHONHASHSEED": "12345"}
    r1 = subprocess.check_output(
        [sys.executable, "-c", code], env={**__import__("os").environ, **env}, text=True
    )
    env2 = {"PYTHONHASHSEED": "67890"}
    r2 = subprocess.check_output(
        [sys.executable, "-c", code], env={**__import__("os").environ, **env2}, text=True
    )
    assert r1.strip() == r2.strip()


# --- Phase 3 加固：真实 collision 测试 ---


def _fake_hasher_same(t: str) -> int:
    """注入 hasher：所有 token 映射到 index 42。"""
    return 42


def test_collision_detected_in_query() -> None:
    """不同 token 映射到相同 index → SparseEncodingError。"""
    enc = LexicalSparseEncoder(_hasher=_fake_hasher_same)
    with pytest.raises(SparseEncodingError, match="collision"):
        enc.encode_query("hello world")


def test_collision_detected_in_document() -> None:
    """文档编码中不同 token collision → SparseEncodingError。"""
    enc = LexicalSparseEncoder(_hasher=_fake_hasher_same)
    with pytest.raises(SparseEncodingError, match="collision"):
        enc.encode_documents(["alpha beta"])
