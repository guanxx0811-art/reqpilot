"""领域层用于区分「未提供」与「显式 None」的哨兵值。

PATCH 语义需要区分三种情况：

- 字段未提供：保持原值。
- 字段显式为 None：清空为 None（仅适用于可空字段）。
- 字段显式为非空值：更新为该值。

用 ``UNSET`` 表示「未提供」，避免与合法的 ``None`` 混淆，且不在 Domain 层传播无类型 dict。
"""

from __future__ import annotations

from typing import Final


class Unset:
    """哨兵类型：表示字段未提供，更新时保持原值。"""

    __slots__ = ()

    def __repr__(self) -> str:
        return "UNSET"


UNSET: Final[Unset] = Unset()
