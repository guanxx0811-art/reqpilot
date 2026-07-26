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

    def test_bool_k_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            precision_at_k([CID_A], {CID_A}, True)  # type: ignore[arg-type]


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

    def test_bool_k_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            recall_at_k([CID_A], {CID_A}, True)  # type: ignore[arg-type]


class TestMacroAverage:
    def test_normal(self) -> None:
        assert macro_average([0.5, 0.7]) == 0.6

    def test_empty_rejected(self) -> None:
        with pytest.raises(ValueError, match="不能为空"):
            macro_average([])

    def test_single(self) -> None:
        assert macro_average([0.3]) == 0.3

    def test_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            macro_average([True, 0.5])  # type: ignore[list-item]

    def test_non_finite_rejected(self) -> None:
        with pytest.raises(ValueError, match="有限数值"):
            macro_average([float("inf")])

    def test_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="0\\.\\.1"):
            macro_average([1.5])

    def test_bool_nested_rejected(self) -> None:
        # precision 返回 float，但如果传入 bool 应被拒绝
        with pytest.raises(ValueError, match="bool"):
            macro_average([0.8, False])  # type: ignore[list-item]
