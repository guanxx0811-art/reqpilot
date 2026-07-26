"""ReviewRun 状态机——纯 Domain，不依赖数据库。"""

from __future__ import annotations

from reqpilot.domain.enums import ReviewRunStatus

#: 源状态 → 允许的目标状态集合。
_ALLOWED_TRANSITIONS: dict[ReviewRunStatus, frozenset[ReviewRunStatus]] = {
    ReviewRunStatus.PENDING: frozenset({ReviewRunStatus.RUNNING}),
    ReviewRunStatus.RUNNING: frozenset(
        {
            ReviewRunStatus.AWAITING_REVIEW,
            ReviewRunStatus.COMPLETED,
            ReviewRunStatus.FAILED,
        }
    ),
    ReviewRunStatus.AWAITING_REVIEW: frozenset(
        {
            ReviewRunStatus.RUNNING,
            ReviewRunStatus.FAILED,
        }
    ),
    ReviewRunStatus.FAILED: frozenset({ReviewRunStatus.RUNNING}),
    ReviewRunStatus.COMPLETED: frozenset(),
}

TERMINAL_STATES: frozenset[ReviewRunStatus] = frozenset({ReviewRunStatus.COMPLETED})


def assert_review_run_transition(
    current: ReviewRunStatus,
    target: ReviewRunStatus,
) -> None:
    """校验 ReviewRun 状态转换合法性，非法转换抛 IllegalStateTransitionError。"""
    if not isinstance(current, ReviewRunStatus):
        raise ValueError(f"current 必须为 ReviewRunStatus，实际: {type(current).__name__}")
    if not isinstance(target, ReviewRunStatus):
        raise ValueError(f"target 必须为 ReviewRunStatus，实际: {type(target).__name__}")
    allowed = _ALLOWED_TRANSITIONS.get(current)
    if allowed is None:
        raise ValueError(f"未知 ReviewRunStatus: {current}")
    from reqpilot.domain.errors import IllegalStateTransitionError

    if target not in allowed:
        raise IllegalStateTransitionError(
            f"ReviewRun 不允许从 {current.value} 转换到 {target.value}"
        )
