"""结构化结论领域状态规则——纯函数。"""

from __future__ import annotations

from reqpilot.domain.enums import ConclusionItemStatus


def can_ai_overwrite(status: ConclusionItemStatus) -> bool:
    """AI 能否直接覆盖当前条目？

    confirmed → False（只能创建 proposal）
    ai_suggested → True（可更新但仍需 revision 记录）
    needs_clarification → False（只能产生 resolution proposal）
    """
    return status == ConclusionItemStatus.AI_SUGGESTED


def can_confirm(status: ConclusionItemStatus) -> bool:
    """是否可以确认？ai_suggested 或 needs_clarification → confirmed。"""
    return status in (ConclusionItemStatus.AI_SUGGESTED, ConclusionItemStatus.NEEDS_CLARIFICATION)


def can_user_edit(status: ConclusionItemStatus) -> bool:
    """用户是否可以直接编辑？所有非废弃状态均可。

    （discarded 判断由调用方通过 discarded_at 检查，不通过 status。）
    """
    return True


def can_discard(status: ConclusionItemStatus) -> bool:
    """是否可以废弃？所有状态均可，包括 confirmed。"""
    return True
