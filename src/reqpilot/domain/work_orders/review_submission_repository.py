"""WorkOrderReviewSubmission Repository 协议。"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.work_orders.review_submission import WorkOrderReviewSubmission


class WorkOrderReviewSubmissionRepository(Protocol):
    def create(self, submission: WorkOrderReviewSubmission) -> WorkOrderReviewSubmission: ...

    def get_by_submission_id(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        submission_id: UUID,
    ) -> WorkOrderReviewSubmission | None: ...
