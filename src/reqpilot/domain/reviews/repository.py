"""ReviewRun Repository Protocol。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource


class ReviewRunRepository(Protocol):
    """ReviewRun 持久化端口。

    所有读取均强制 project_id 过滤。
    """

    def create(self, run: ReviewRun, sources: Sequence[ReviewRunSource]) -> ReviewRun:
        """创建 ReviewRun 及关联的 ReviewRunSource 列表。
        sources 为空时创建无关联版本的 run。
        """
        ...

    def get_by_id(self, project_id: UUID, review_run_id: UUID) -> ReviewRun | None:
        """按 project_id 隔离获取。"""
        ...

    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> list[ReviewRun]:
        """按 project_id 列表，按 created_at DESC。"""
        ...

    def list_sources(self, project_id: UUID, review_run_id: UUID) -> list[ReviewRunSource]:
        """获取 ReviewRun 的选中版本列表，按 ordinal ASC。"""
        ...

    def claim_for_execution(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
        stale_before: datetime,
    ) -> ReviewRun:
        """Claim PENDING 或 stale RUNNING 或 FAILED ReviewRun 为 RUNNING。

        PENDING → RUNNING（设置 token/started_at/processing_started_at）。
        FAILED → RUNNING（同一 run 重试，保留 identity）。
        RUNNING + stale → takeover（替换 token/processing_started_at）。
        AWAITING_REVIEW / COMPLETED → 拒绝。
        """
        ...

    def mark_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        """RUNNING → AWAITING_REVIEW，校验 processing_token。"""
        ...

    def resume_after_human_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        """AWAITING_REVIEW → RUNNING，校验 processing_token。"""
        ...

    def complete(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        """RUNNING → COMPLETED，设置 completed_at，校验 processing_token。"""
        ...

    def fail(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewRun:
        """RUNNING/AWAITING_REVIEW → FAILED，校验 processing_token。"""
        ...
