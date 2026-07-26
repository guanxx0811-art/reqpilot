"""Precision@K / Recall@K 单元测试。"""

from __future__ import annotations

from uuid import UUID

import pytest

from reqpilot.evaluation.metrics import macro_average, precision_at_k, recall_at_k

CID_A = UUID("a0000000-0000-0000-0000-000000000001")
CID_B = UUID("a0000000-0000-0000-0000-000000000002")
CID_C = UUID("a0000000-0000-0000-0000-000000000003")


class TestPrecisionAtK:
    def test_all_relevant(self) -> None:
        p = precision_at_k([CID_A, CID_B], {CID_A, CID_B}, 2)
        assert p == 1.0

    def test_half_relevant(self) -> None:
        p = precision_at_k([CID_A, CID_B], {CID_A}, 2)
        assert p == 0.5

    def test_k_smaller_than_list(self) -> None:
        p = precision_at_k([CID_A, CID_B, CID_C], {CID_A}, 1)
        assert p == 1.0

    def test_empty_prediction(self) -> None:
        p = precision_at_k([], {CID_A}, 5)
        assert p == 0.0

    def test_k_0_rejected(self) -> None:
        with pytest.raises(ValueError):
            precision_at_k([CID_A], {CID_A}, 0)

    def test_empty_relevant_rejected(self) -> None:
        with pytest.raises(ValueError, match="relevant"):
            precision_at_k([CID_A], set(), 5)

    def test_duplicate_prediction_rejected(self) -> None:
        with pytest.raises(ValueError, match="重复"):
            precision_at_k([CID_A, CID_A], {CID_A}, 5)

    def test_k_larger_than_prediction(self) -> None:
        p = precision_at_k([CID_A], {CID_A}, 10)
        assert p == 1.0


class TestRecallAtK:
    def test_all_found(self) -> None:
        r = recall_at_k([CID_A, CID_B], {CID_A, CID_B}, 2)
        assert r == 1.0

    def test_half_found(self) -> None:
        r = recall_at_k([CID_A], {CID_A, CID_B}, 2)
        assert r == 0.5

    def test_none_found(self) -> None:
        r = recall_at_k([CID_C], {CID_A, CID_B}, 2)
        assert r == 0.0

    def test_empty_prediction(self) -> None:
        r = recall_at_k([], {CID_A}, 5)
        assert r == 0.0

    def test_k_0_rejected(self) -> None:
        with pytest.raises(ValueError):
            recall_at_k([CID_A], {CID_A}, 0)


class TestMacroAverage:
    def test_normal(self) -> None:
        assert macro_average([0.5, 0.7]) == 0.6

    def test_empty(self) -> None:
        assert macro_average([]) == 0.0

    def test_single(self) -> None:
        assert macro_average([0.3]) == 0.3
