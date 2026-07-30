"""ReviewRunRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    NotFoundError,
    StaleProcessingConflictError,
)
from reqpilot.domain.reviews.entity import (
    ReviewRun,
    ReviewRunSource,
    validate_error_code,
    validate_error_message,
)
from reqpilot.domain.reviews.state import assert_review_run_transition
from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord
from reqpilot.infrastructure.database.models.review_run_source import ReviewRunSourceRecord


class SqlAlchemyReviewRunRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, run: ReviewRun, sources: Sequence[ReviewRunSource]) -> ReviewRun:
        # 仅允许 PENDING
        if run.status is not ReviewRunStatus.PENDING:
            raise ValueError(f"create 只允许 PENDING 状态，实际: {run.status.value}")

        # 预验证 sources
        seen_doc_versions: set[UUID] = set()
        seen_ordinals: set[int] = set()
        for src in sources:
            if src.project_id != run.project_id:
                raise ValueError(
                    f"source project_id ({src.project_id}) 与 run ({run.project_id}) 不一致"
                )
            if src.review_run_id != run.id:
                raise ValueError(
                    f"source review_run_id ({src.review_run_id}) 与 run ({run.id}) 不一致"
                )
            if src.document_version_id in seen_doc_versions:
                raise ValueError(f"source document_version_id 重复: {src.document_version_id}")
            seen_doc_versions.add(src.document_version_id)
            if src.ordinal in seen_ordinals:
                raise ValueError(f"source ordinal 重复: {src.ordinal}")
            seen_ordinals.add(src.ordinal)

        record = ReviewRunRecord(
            id=run.id,
            project_id=run.project_id,
            work_order_id=run.work_order_id,
            review_goal=run.review_goal,
            status=run.status.value,
        )
        self._session.add(record)
        self._session.flush()

        for src in sources:
            src_record = ReviewRunSourceRecord(
                id=src.id,
                project_id=src.project_id,
                review_run_id=src.review_run_id,
                document_id=src.document_id,
                document_version_id=src.document_version_id,
                ordinal=src.ordinal,
            )
            self._session.add(src_record)
        if sources:
            self._session.flush()

        return _review_run_to_entity(record)

    def get_by_id(self, project_id: UUID, review_run_id: UUID) -> ReviewRun | None:
        stmt = select(ReviewRunRecord).where(
            ReviewRunRecord.project_id == project_id,
            ReviewRunRecord.id == review_run_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _review_run_to_entity(record) if record else None

    def list_by_work_order(self, project_id: UUID, work_order_id: UUID) -> list[ReviewRun]:
        stmt = (
            select(ReviewRunRecord)
            .where(
                ReviewRunRecord.project_id == project_id,
                ReviewRunRecord.work_order_id == work_order_id,
            )
            .order_by(ReviewRunRecord.created_at.desc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_review_run_to_entity(r) for r in records]

    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> list[ReviewRun]:
        stmt = (
            select(ReviewRunRecord)
            .where(ReviewRunRecord.project_id == project_id)
            .order_by(ReviewRunRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_review_run_to_entity(r) for r in records]

    def list_sources(self, project_id: UUID, review_run_id: UUID) -> list[ReviewRunSource]:
        stmt = (
            select(ReviewRunSourceRecord)
            .where(
                ReviewRunSourceRecord.project_id == project_id,
                ReviewRunSourceRecord.review_run_id == review_run_id,
            )
            .order_by(ReviewRunSourceRecord.ordinal.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_source_to_entity(r) for r in records]

    # ------------------------------------------------------------------ #
    # 状态转换
    # ------------------------------------------------------------------ #

    def claim_for_execution(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
        stale_before: datetime,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        current = ReviewRunStatus(record.status)

        if current is ReviewRunStatus.PENDING:
            assert_review_run_transition(current, ReviewRunStatus.RUNNING)
            record.status = ReviewRunStatus.RUNNING.value
            record.processing_token = token
            record.processing_started_at = datetime.now(UTC)
            if record.started_at is None:
                record.started_at = datetime.now(UTC)
            self._session.flush()
            return _review_run_to_entity(record)

        if current is ReviewRunStatus.FAILED:
            assert_review_run_transition(current, ReviewRunStatus.RUNNING)
            record.status = ReviewRunStatus.RUNNING.value
            record.processing_token = token
            record.processing_started_at = datetime.now(UTC)
            record.error_code = None
            record.error_message = None
            self._session.flush()
            return _review_run_to_entity(record)

        if current is ReviewRunStatus.RUNNING and _is_stale(record, stale_before):
            # stale takeover：替换 lease，保留 started_at，不写 error_code
            record.processing_token = token
            record.processing_started_at = datetime.now(UTC)
            self._session.flush()
            return _review_run_to_entity(record)

        raise IllegalStateTransitionError(
            f"ReviewRun {review_run_id} 状态 {record.status} 不允许 claim"
        )

    def mark_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        _assert_token(record, token)
        assert_review_run_transition(
            ReviewRunStatus(record.status), ReviewRunStatus.AWAITING_REVIEW
        )
        record.status = ReviewRunStatus.AWAITING_REVIEW.value
        # 清除 lease
        record.processing_token = None
        record.processing_started_at = None
        self._session.flush()
        return _review_run_to_entity(record)

    def mark_cancelled(
        self,
        project_id: UUID,
        review_run_id: UUID,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        record.status = ReviewRunStatus.FAILED.value
        record.error_code = "cancelled"
        record.error_message = "WorkOrder cancelled"
        record.processing_token = None
        record.processing_started_at = None
        record.completed_at = __import__("datetime").datetime.now(UTC)
        self._session.flush()
        return _review_run_to_entity(record)

    def resume_after_human_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        assert_review_run_transition(ReviewRunStatus(record.status), ReviewRunStatus.RUNNING)
        # 设置新 lease，不比对旧 token（lease 已释放）
        record.status = ReviewRunStatus.RUNNING.value
        record.processing_token = token
        record.processing_started_at = datetime.now(UTC)
        self._session.flush()
        return _review_run_to_entity(record)

    def complete(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        _assert_token(record, token)
        assert_review_run_transition(ReviewRunStatus(record.status), ReviewRunStatus.COMPLETED)
        record.status = ReviewRunStatus.COMPLETED.value
        record.completed_at = datetime.now(UTC)
        # 清 lease + 错误
        record.processing_token = None
        record.processing_started_at = None
        record.error_code = None
        record.error_message = None
        self._session.flush()
        return _review_run_to_entity(record)

    def fail_execution(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        _assert_token(record, token)
        assert_review_run_transition(ReviewRunStatus(record.status), ReviewRunStatus.FAILED)
        record.status = ReviewRunStatus.FAILED.value
        record.error_code = validate_error_code(error_code)
        record.error_message = validate_error_message(error_message)
        record.processing_token = None
        record.processing_started_at = None
        self._session.flush()
        return _review_run_to_entity(record)

    def fail_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewRun:
        record = self._get_for_update(project_id, review_run_id)
        assert_review_run_transition(ReviewRunStatus(record.status), ReviewRunStatus.FAILED)
        record.status = ReviewRunStatus.FAILED.value
        record.error_code = validate_error_code(error_code)
        record.error_message = validate_error_message(error_message)
        # lease 已在 mark_awaiting_review 时清除
        record.processing_token = None
        record.processing_started_at = None
        self._session.flush()
        return _review_run_to_entity(record)

    # ------------------------------------------------------------------ #
    # 执行租约管理
    # ------------------------------------------------------------------ #

    def renew_execution_lease(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
    ) -> ReviewRun:
        """更新 processing_started_at，延长执行租约。"""
        record = self._get_for_update(project_id, review_run_id)
        current = ReviewRunStatus(record.status)
        if current is not ReviewRunStatus.RUNNING:
            raise IllegalStateTransitionError(f"renew 仅允许 RUNNING，当前: {record.status}")
        _assert_token(record, processing_token)
        record.processing_started_at = datetime.now(UTC)
        self._session.flush()
        return _review_run_to_entity(record)

    def takeover_stale_running(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
        stale_before: datetime,
    ) -> ReviewRun:
        """stale RUNNING takeover：校验旧 lease 已 stale，写入新 token。"""
        record = self._get_for_update(project_id, review_run_id)
        current = ReviewRunStatus(record.status)
        if current is not ReviewRunStatus.RUNNING:
            raise IllegalStateTransitionError(f"takeover 仅允许 RUNNING，当前: {record.status}")
        if record.processing_started_at is None:
            raise IllegalStateTransitionError("takeover 不允许无 processing_started_at")
        if record.processing_started_at >= stale_before:
            raise IllegalStateTransitionError(f"ReviewRun {review_run_id} 不 stale")
        record.processing_token = processing_token
        record.processing_started_at = datetime.now(UTC)
        self._session.flush()
        return _review_run_to_entity(record)

    def fence_execution_lease(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
    ) -> ReviewRun:
        """事务内执行租约 fence。同 renew，但语义上用于与持久化共享行锁。"""
        record = self._get_for_update(project_id, review_run_id)
        current = ReviewRunStatus(record.status)
        if current is not ReviewRunStatus.RUNNING:
            raise IllegalStateTransitionError(f"fence 仅允许 RUNNING，当前: {record.status}")
        _assert_token(record, processing_token)
        record.processing_started_at = datetime.now(UTC)
        self._session.flush()
        return _review_run_to_entity(record)

    def ensure_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
    ) -> ReviewRun:
        """原子确保 AWAITING_REVIEW 状态——application 层幂等。"""
        record = self._get_for_update(project_id, review_run_id)
        current = ReviewRunStatus(record.status)

        if current is ReviewRunStatus.AWAITING_REVIEW:
            # 目标状态已达成，幂等返回
            return _review_run_to_entity(record)

        if current is ReviewRunStatus.RUNNING:
            _assert_token(record, processing_token)
            assert_review_run_transition(current, ReviewRunStatus.AWAITING_REVIEW)
            record.status = ReviewRunStatus.AWAITING_REVIEW.value
            record.processing_token = None
            record.processing_started_at = None
            self._session.flush()
            return _review_run_to_entity(record)

        raise IllegalStateTransitionError(f"ensure_awaiting_review 不允许从 {record.status} 转换")

    # ------------------------------------------------------------------ #
    # 内部辅助
    # ------------------------------------------------------------------ #

    def reset_to_pending(
        self,
        project_id: UUID,
        review_run_id: UUID,
    ) -> ReviewRun:
        """FAILED → PENDING，清除 lease 和错误信息。"""
        record = self._get_for_update(project_id, review_run_id)
        current = ReviewRunStatus(record.status)
        if current is not ReviewRunStatus.FAILED:
            raise IllegalStateTransitionError(
                f"reset_to_pending 仅允许 FAILED，当前: {record.status}"
            )
        record.status = ReviewRunStatus.PENDING.value
        record.processing_token = None
        record.processing_started_at = None
        record.error_code = None
        record.error_message = None
        self._session.flush()
        return _review_run_to_entity(record)

    def reset_failed_to_pending_cas(
        self,
        project_id: UUID,
        review_run_id: UUID,
    ) -> bool:
        """CAS: UPDATE WHERE status='failed' RETURNING id。

        返回 True 表示成功获得 retry 所有权。
        返回 False 表示该行已不再是 FAILED。
        """
        result = self._session.execute(
            __import__("sqlalchemy").text(
                "UPDATE review_runs "
                "SET status = 'pending', "
                "processing_token = NULL, "
                "processing_started_at = NULL, "
                "error_code = NULL, "
                "error_message = NULL, "
                "updated_at = now() "
                "WHERE project_id = :pid AND id = :rid AND status = 'failed' "
                "RETURNING id"
            ),
            {"pid": project_id, "rid": review_run_id},
        )
        row = result.fetchone()
        return row is not None

    def _get_for_update(self, project_id: UUID, review_run_id: UUID) -> ReviewRunRecord:
        stmt = (
            select(ReviewRunRecord)
            .where(
                ReviewRunRecord.project_id == project_id,
                ReviewRunRecord.id == review_run_id,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise NotFoundError(f"ReviewRun {review_run_id} 不存在")
        return record


def _is_stale(record: ReviewRunRecord, stale_before: datetime) -> bool:
    started = record.processing_started_at
    return started is not None and started < stale_before


def _assert_token(record: ReviewRunRecord, expected: UUID) -> None:
    current = record.processing_token
    if current is None or current != expected:
        raise StaleProcessingConflictError("processing_token 不匹配，状态已被新任务覆盖")


def _review_run_to_entity(record: ReviewRunRecord) -> ReviewRun:
    return ReviewRun(
        id=record.id,
        project_id=record.project_id,
        work_order_id=record.work_order_id,
        review_goal=record.review_goal,
        status=ReviewRunStatus(record.status),
        processing_token=record.processing_token,
        processing_started_at=record.processing_started_at,
        started_at=record.started_at,
        completed_at=record.completed_at,
        error_code=record.error_code,
        error_message=record.error_message,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _source_to_entity(record: ReviewRunSourceRecord) -> ReviewRunSource:
    return ReviewRunSource(
        id=record.id,
        project_id=record.project_id,
        review_run_id=record.review_run_id,
        document_id=record.document_id,
        document_version_id=record.document_version_id,
        ordinal=record.ordinal,
        created_at=record.created_at,
    )
