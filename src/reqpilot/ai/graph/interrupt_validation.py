"""Interrupt state 与 payload 验证——供 start_workflow 与 recovery 复用。"""

from __future__ import annotations

from uuid import UUID

from langgraph.types import StateSnapshot

from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus

_EXPECTED_PAYLOAD_KEYS = frozenset(
    {"workflow_execution_id", "project_id", "review_run_id", "status"}
)


def validate_interrupt_state(
    snap: StateSnapshot,
    *,
    project_id: UUID,
    review_run_id: UUID,
    workflow_execution_id: UUID,
) -> None:
    """验证 graph state 的 interrupt 符合 I3 contract。

    Raises RuntimeError on any mismatch.
    """
    if snap is None:
        raise RuntimeError("interrupt validation: state snapshot is None")
    if snap.next != ("human_review",):
        raise RuntimeError(
            f"interrupt validation: expected next=('human_review',), "
            f"got {snap.next}"
        )

    interrupts = getattr(snap, "interrupts", ())
    if not interrupts or len(interrupts) != 1:
        raise RuntimeError(
            f"interrupt validation: expected exactly 1 interrupt, "
            f"got {len(interrupts) if interrupts else 0}"
        )

    payload = interrupts[0].value
    if not isinstance(payload, dict):
        raise RuntimeError("interrupt validation: payload is not a dict")

    _validate_payload(payload, project_id, review_run_id, workflow_execution_id)

    values = snap.values
    if not isinstance(values, dict):
        raise RuntimeError("interrupt validation: state values is not a dict")

    if values.get("workflow_execution_id") != workflow_execution_id:
        raise RuntimeError("interrupt validation: state workflow_execution_id mismatch")
    if values.get("project_id") != project_id:
        raise RuntimeError("interrupt validation: state project_id mismatch")
    if values.get("review_run_id") != review_run_id:
        raise RuntimeError("interrupt validation: state review_run_id mismatch")
    if values.get("review_run_status") != ReviewRunStatus.AWAITING_REVIEW.value:
        raise RuntimeError(
            f"interrupt validation: state review_run_status="
            f"{values.get('review_run_status')}, expected awaiting_review"
        )
    if values.get("workflow_status") != WorkflowExecutionStatus.AWAITING_HUMAN.value:
        raise RuntimeError(
            f"interrupt validation: state workflow_status="
            f"{values.get('workflow_status')}, expected awaiting_human"
        )


def _validate_payload(
    payload: dict[str, str],
    project_id: UUID,
    review_run_id: UUID,
    workflow_execution_id: UUID,
) -> None:
    actual_keys = set(payload.keys())
    if actual_keys != _EXPECTED_PAYLOAD_KEYS:
        raise RuntimeError(
            f"interrupt validation: payload keys {actual_keys}, "
            f"expected {_EXPECTED_PAYLOAD_KEYS}"
        )

    # no sensitive fields
    forbidden = {"token", "processing_token", "lease", "comment", "actor_id", "submission_id"}
    found = forbidden & actual_keys
    if found:
        raise RuntimeError(f"interrupt validation: payload contains forbidden keys: {found}")

    if UUID(payload["workflow_execution_id"]) != workflow_execution_id:
        raise RuntimeError("interrupt validation: payload workflow_execution_id mismatch")
    if UUID(payload["project_id"]) != project_id:
        raise RuntimeError("interrupt validation: payload project_id mismatch")
    if UUID(payload["review_run_id"]) != review_run_id:
        raise RuntimeError("interrupt validation: payload review_run_id mismatch")
    if payload["status"] != ReviewRunStatus.AWAITING_REVIEW.value:
        raise RuntimeError(
            f"interrupt validation: payload status={payload['status']}, "
            f"expected {ReviewRunStatus.AWAITING_REVIEW.value}"
        )
