"""Brainstorm 领域状态规则——不可变的 frozen set 和纯函数。"""

from __future__ import annotations

from reqpilot.domain.enums import BrainstormSessionStatus, SkillRunStatus

# ── Session 状态规则 ──

ARCHIVABLE_STATUSES: frozenset[BrainstormSessionStatus] = frozenset(
    {BrainstormSessionStatus.ACTIVE}
)
RESTORABLE_STATUSES: frozenset[BrainstormSessionStatus] = frozenset(
    {BrainstormSessionStatus.ARCHIVED}
)

# ── SkillRun 状态规则 ──

ACTIVE_RUN_STATUSES: frozenset[SkillRunStatus] = frozenset(
    {SkillRunStatus.QUEUED, SkillRunStatus.RUNNING}
)

CANCELLABLE_STATUSES: frozenset[SkillRunStatus] = frozenset(
    {SkillRunStatus.QUEUED, SkillRunStatus.RUNNING}
)

TERMINAL_RUN_STATUSES: frozenset[SkillRunStatus] = frozenset(
    {SkillRunStatus.SUCCEEDED, SkillRunStatus.FAILED, SkillRunStatus.CANCELLED}
)


def can_transition_run(current: SkillRunStatus, target: SkillRunStatus) -> bool:
    """判断 SkillRun 状态转换是否合法。

    QUEUED → RUNNING → SUCCEEDED / FAILED / CANCELLED
    QUEUED / RUNNING → CANCELLATION_REQUESTED → CANCELLED
    """
    # 终态不可再转换
    if current in TERMINAL_RUN_STATUSES:
        return False

    # → CANCELLATION_REQUESTED（仅从 active）
    if target == SkillRunStatus.CANCELLATION_REQUESTED:
        return current in CANCELLABLE_STATUSES

    # → CANCELLED（从 active 或 cancellation_requested）
    if target == SkillRunStatus.CANCELLED:
        return current in CANCELLABLE_STATUSES or current == SkillRunStatus.CANCELLATION_REQUESTED

    # → RUNNING（仅从 QUEUED）
    if target == SkillRunStatus.RUNNING:
        return current == SkillRunStatus.QUEUED

    # → SUCCEEDED / FAILED（仅从 RUNNING）
    if target in (SkillRunStatus.SUCCEEDED, SkillRunStatus.FAILED):
        return current == SkillRunStatus.RUNNING

    return False
