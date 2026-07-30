"""WorkOrder 阶段与状态规则——纯 Domain，不依赖数据库。

规则：
- 阶段按顺序解锁：DOCUMENT_PREPARATION → AI_REVIEW → HUMAN_REVIEW → REQUIREMENT_REGISTRATION。
- 终态：COMPLETED / CANCELLED。
- 未完成状态集合用于版本族唯一约束。
"""

from __future__ import annotations

from reqpilot.domain.enums import WorkOrderPhase, WorkOrderStatus

#: 阶段按解锁顺序排列。
PHASE_ORDER: tuple[WorkOrderPhase, ...] = (
    WorkOrderPhase.DOCUMENT_PREPARATION,
    WorkOrderPhase.AI_REVIEW,
    WorkOrderPhase.HUMAN_REVIEW,
    WorkOrderPhase.REQUIREMENT_REGISTRATION,
)

#: 未完成状态——同版本族最多一个。
INCOMPLETE_STATUSES: frozenset[WorkOrderStatus] = frozenset(
    {
        WorkOrderStatus.DRAFT,
        WorkOrderStatus.AI_REVIEW_QUEUED,
        WorkOrderStatus.AI_REVIEW_RUNNING,
        WorkOrderStatus.AI_REVIEW_PENDING_CONFIRMATION,
        WorkOrderStatus.AWAITING_HUMAN_REVIEW,
        WorkOrderStatus.HUMAN_REVIEW_IN_PROGRESS,
        WorkOrderStatus.REGISTRATION_IN_PROGRESS,
        WorkOrderStatus.REGISTRATION_FAILED,
        WorkOrderStatus.CANCELLING,
        WorkOrderStatus.CANCEL_FAILED,
    }
)

#: 终态集合——已完成或已作废。
TERMINAL_STATUSES: frozenset[WorkOrderStatus] = frozenset(
    {WorkOrderStatus.COMPLETED, WorkOrderStatus.CANCELLED}
)


def phase_index(phase: WorkOrderPhase) -> int:
    """返回阶段在解锁顺序中的位置（0-based）。"""
    try:
        return PHASE_ORDER.index(phase)
    except ValueError:
        raise ValueError(f"未知 WorkOrderPhase: {phase}") from None


def is_phase_unlocked(target: WorkOrderPhase, current: WorkOrderPhase) -> bool:
    """target 阶段是否已解锁（即其 index <= current 的 index）。"""
    return phase_index(target) <= phase_index(current)


def get_next_phase(current: WorkOrderPhase) -> WorkOrderPhase | None:
    """返回下一阶段，已是最后一阶段时返回 None。"""
    idx = phase_index(current)
    if idx + 1 < len(PHASE_ORDER):
        return PHASE_ORDER[idx + 1]
    return None
