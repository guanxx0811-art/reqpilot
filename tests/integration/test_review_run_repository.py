"""ReviewRun Repository 集成测试。"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    StaleProcessingConflictError,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

_STALE = timedelta(minutes=5)


def _stale_before() -> datetime:
    return datetime.now(UTC) - _STALE


def _seed_project(uow: SqlAlchemyUnitOfWork) -> Project:
    p = Project(name="test-project")
    uow.projects.create(p)
    uow.commit()
    return p


def _make_uow_factory(db_connection, db_session) -> Callable[[], SqlAlchemyUnitOfWork]:
    factory = sessionmaker(
        bind=db_connection,
        class_=Session,
        future=True,
        join_transaction_mode="create_savepoint",
    )
    return lambda: SqlAlchemyUnitOfWork(factory)


class TestReviewRunCreate:
    def test_create_without_sources(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = ReviewRun(project_id=p.id, review_goal="测试评审")
            created = uow.review_runs.create(run, [])
            uow.commit()
            assert created.id == run.id
            assert created.status is ReviewRunStatus.PENDING

    def test_create_with_sources(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            from reqpilot.domain.document_versions.entity import DocumentVersion
            from reqpilot.domain.documents.entity import Document
            from reqpilot.domain.enums import DocumentType, SourceKind

            doc = Document(project_id=p.id, title="test-doc")
            uow.documents.create(doc)
            uow.commit()
            dv = DocumentVersion(
                project_id=p.id,
                document_id=doc.id,
                document_type=DocumentType.TXT,
                source_kind=SourceKind.FILE,
                version_number=1,
                filename="test.txt",
            )
            uow.document_versions.create(dv)
            uow.commit()

            run = ReviewRun(project_id=p.id)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=run.id,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            created = uow.review_runs.create(run, [src])
            uow.commit()
            sources = uow.review_runs.list_sources(p.id, created.id)
            assert len(sources) == 1
            assert sources[0].ordinal == 0

    def test_list_by_project(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            result = uow.review_runs.list_by_project(p.id)
            assert len(result) >= 2

    def test_project_isolation(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p1 = Project(name="p1")
            p2 = Project(name="p2")
            uow.projects.create(p1)
            uow.projects.create(p2)
            uow.commit()
            run = uow.review_runs.create(ReviewRun(project_id=p1.id), [])
            uow.commit()
            assert uow.review_runs.get_by_id(p2.id, run.id) is None


class TestReviewRunClaim:
    def test_claim_pending(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            claimed = uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            assert claimed.status is ReviewRunStatus.RUNNING
            assert claimed.processing_token == token
            assert claimed.processing_started_at is not None
            assert claimed.started_at is not None

    def test_claim_non_stale_running_rejected(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.claim_for_execution(p.id, run.id, uuid4(), _stale_before())

    def test_claim_failed_retry(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.fail_execution(p.id, run.id, token, "test_err", "test failure")
            uow.commit()
            new_token = uuid4()
            retried = uow.review_runs.claim_for_execution(p.id, run.id, new_token, _stale_before())
            uow.commit()
            assert retried.status is ReviewRunStatus.RUNNING
            assert retried.processing_token == new_token

    def test_complete_terminal(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.complete(p.id, run.id, token)
            uow.commit()
            final = uow.review_runs.get_by_id(p.id, run.id)
            assert final is not None
            assert final.status is ReviewRunStatus.COMPLETED
            assert final.completed_at is not None
            assert final.processing_token is None

    def test_token_mismatch_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            uow.review_runs.claim_for_execution(p.id, run.id, uuid4(), _stale_before())
            uow.commit()
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.complete(p.id, run.id, uuid4())

    def test_awaiting_review_flow(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            awaiting = uow.review_runs.mark_awaiting_review(p.id, run.id, token)
            uow.commit()
            assert awaiting.status is ReviewRunStatus.AWAITING_REVIEW
            # AWAITING_REVIEW 释放了 lease
            assert awaiting.processing_token is None
            assert awaiting.processing_started_at is None
            # resume 使用新 token
            new_token = uuid4()
            resumed = uow.review_runs.resume_after_human_review(p.id, run.id, new_token)
            uow.commit()
            assert resumed.status is ReviewRunStatus.RUNNING
            assert resumed.processing_token == new_token

    def test_stale_takeover(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        """stale RUNNING 可以被新 token takeover，不写 error_code。"""
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            old_token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, old_token, _stale_before())
            uow.commit()
            # 手动让 processing_started_at 变成 stale
            from sqlalchemy import update

            from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord

            uow._session.execute(
                update(ReviewRunRecord)
                .where(ReviewRunRecord.id == run.id)
                .values(processing_started_at=datetime.now(UTC) - timedelta(minutes=10))
            )
            uow._session.flush()
            uow.commit()

            new_token = uuid4()
            taken = uow.review_runs.claim_for_execution(p.id, run.id, new_token, _stale_before())
            uow.commit()
            assert taken.processing_token == new_token
            # stale takeover 不写 error_code
            assert taken.error_code is None
            assert taken.error_message is None

    def test_takeover_old_token_invalid(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """takeover 后旧 token 无法操作。"""
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            old_token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, old_token, _stale_before())
            uow.commit()
            from sqlalchemy import update

            from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord

            uow._session.execute(
                update(ReviewRunRecord)
                .where(ReviewRunRecord.id == run.id)
                .values(processing_started_at=datetime.now(UTC) - timedelta(minutes=10))
            )
            uow._session.flush()
            uow.commit()

            new_token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, new_token, _stale_before())
            uow.commit()
            # 旧 token 无法 complete
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.complete(p.id, run.id, old_token)

    def test_fail_awaiting_review(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        """AWAITING_REVIEW → FAILED 不需要 worker token。"""
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.mark_awaiting_review(p.id, run.id, token)
            uow.commit()
            failed = uow.review_runs.fail_awaiting_review(
                p.id, run.id, "human_rejected", "人工拒绝"
            )
            uow.commit()
            assert failed.status is ReviewRunStatus.FAILED
            assert failed.error_code == "human_rejected"
            assert failed.processing_token is None

    def test_completed_not_claimable(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.complete(p.id, run.id, token)
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.claim_for_execution(p.id, run.id, uuid4(), _stale_before())

    def test_get_by_id_not_found(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            assert uow.review_runs.get_by_id(p.id, uuid4()) is None


class TestConcurrentClaim:
    def test_second_claim_after_commit_raises(self, db_connection, db_session) -> None:
        """第二个 claim 在 commit 后被拒绝（顺序测试，非并发）。"""
        uow_factory = _make_uow_factory(db_connection, db_session)

        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            run_id = run.id
            project_id = p.id

        factory1 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        factory2 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )

        uow1 = SqlAlchemyUnitOfWork(factory1)
        uow2 = SqlAlchemyUnitOfWork(factory2)

        with uow1, uow2:
            token1 = uuid4()
            token2 = uuid4()

            uow1.review_runs.claim_for_execution(project_id, run_id, token1, _stale_before())
            uow1.commit()

            try:
                uow2.review_runs.claim_for_execution(project_id, run_id, token2, _stale_before())
                uow2.commit()
                # 如果第二个也成功，至少 token 不应相同
                # 但这是非 stale RUNNING → 应该抛异常
                pytest.fail("第二个 claim 应该失败")
            except IllegalStateTransitionError:
                pass

        # 验证最终状态
        with uow_factory() as verify:
            final = verify.review_runs.get_by_id(project_id, run_id)
            assert final is not None
            assert final.status is ReviewRunStatus.RUNNING
            assert final.processing_token in (token1, token2)


# ------------------------------------------------------------------ #
# P5-B3e: 执行租约管理
# ------------------------------------------------------------------ #


class TestRenewExecutionLease:
    def test_renew_running_matching_token(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            claimed = uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            old_started = claimed.processing_started_at
            renewed = uow.review_runs.renew_execution_lease(p.id, run.id, token)
            uow.commit()
            assert renewed.status is ReviewRunStatus.RUNNING
            assert renewed.processing_token == token
            assert renewed.processing_started_at is not None
            assert renewed.processing_started_at >= old_started

    def test_renew_not_running_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.renew_execution_lease(p.id, run.id, uuid4())

    def test_renew_stale_token_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.renew_execution_lease(p.id, run.id, uuid4())

    def test_renew_updates_started_at_not_status_or_error(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            renewed = uow.review_runs.renew_execution_lease(p.id, run.id, token)
            uow.commit()
            assert renewed.error_code is None
            assert renewed.error_message is None


class TestFenceExecutionLease:
    def test_fence_running_matching_token(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            fenced = uow.review_runs.fence_execution_lease(p.id, run.id, token)
            uow.commit()
            assert fenced.status is ReviewRunStatus.RUNNING
            assert fenced.processing_token == token

    def test_fence_stale_token_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.fence_execution_lease(p.id, run.id, uuid4())

    def test_fence_not_running_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.fence_execution_lease(p.id, run.id, uuid4())


class TestEnsureAwaitingReview:
    def test_ensure_running_matching_token(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            result = uow.review_runs.ensure_awaiting_review(p.id, run.id, token)
            uow.commit()
            assert result.status is ReviewRunStatus.AWAITING_REVIEW
            assert result.processing_token is None
            assert result.processing_started_at is None

    def test_ensure_already_awaiting_idempotent(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.mark_awaiting_review(p.id, run.id, token)
            uow.commit()
            # token 已清除，但 ensure 应对 AWAITING_REVIEW 幂等
            result = uow.review_runs.ensure_awaiting_review(p.id, run.id, token)
            uow.commit()
            assert result.status is ReviewRunStatus.AWAITING_REVIEW

    def test_ensure_running_mismatch_token_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.ensure_awaiting_review(p.id, run.id, uuid4())

    def test_ensure_completed_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.complete(p.id, run.id, token)
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.ensure_awaiting_review(p.id, run.id, uuid4())

    def test_ensure_failed_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.fail_execution(p.id, run.id, token, "test_err", "test")
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.ensure_awaiting_review(p.id, run.id, uuid4())

    def test_ensure_pending_raises(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            with pytest.raises(IllegalStateTransitionError):
                uow.review_runs.ensure_awaiting_review(p.id, run.id, uuid4())


# ------------------------------------------------------------------ #
# P5-B3e 补证：concurrent ensure
# ------------------------------------------------------------------ #


class TestConcurrentEnsure:
    def test_two_concurrent_ensure_both_succeed(self, db_connection) -> None:
        """两个独立 UoW/Session 并发 ensure_awaiting_review——两者成功，最终 AWAITING_REVIEW。"""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        rid = uuid4()
        token = uuid4()
        uow_f = _make_uow_factory(db_connection, None)  # use savepoint factory for setup
        with uow_f() as uow:
            p = _seed_project(uow)
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [])
            uow.commit()
            uow.review_runs.claim_for_execution(p.id, rid, token, _stale_before())
            uow.commit()
            pid = p.id

        # 独立 Session factory per worker——不用 savepoint
        factory1 = sessionmaker(bind=db_connection, class_=Session, future=True)
        factory2 = sessionmaker(bind=db_connection, class_=Session, future=True)

        results: list[object] = []
        barrier = Barrier(2)

        def _worker(factory):
            uow = SqlAlchemyUnitOfWork(factory)
            with uow:
                try:
                    barrier.wait(timeout=10)
                    result = uow.review_runs.ensure_awaiting_review(pid, rid, token)
                    uow.commit()
                    results.append(result)
                except Exception as exc:
                    uow.rollback()
                    results.append(exc)

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_worker, factory1)
            f2 = executor.submit(_worker, factory2)
            f1.result(timeout=30)
            f2.result(timeout=30)

        assert len(results) == 2
        successes = [r for r in results if isinstance(r, ReviewRun)]
        assert len(successes) == 2
        for s in successes:
            assert s.status == ReviewRunStatus.AWAITING_REVIEW

        with uow_f() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run.status == ReviewRunStatus.AWAITING_REVIEW
            assert run.processing_token is None
            assert run.processing_started_at is None


# ------------------------------------------------------------------ #
# P5-B3e 补证：fence vs stale takeover 行锁串行化
# ------------------------------------------------------------------ #


class TestFenceVsTakeoverSerialization:
    def test_fence_holds_lock_blocks_stale_takeover(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        """Session A fence 持有行锁；Session B stale claim 被阻塞；
        Session A commit 后 Session B 因 started_at 刷新被拒绝为 non-stale。
        """
        rid = uuid4()
        token_a = uuid4()
        with uow_factory() as uow:
            p = _seed_project(uow)
            uow.review_runs.create(ReviewRun(project_id=p.id, id=rid), [])
            uow.commit()
            uow.review_runs.claim_for_execution(p.id, rid, token_a, _stale_before())
            uow.commit()
            pid = p.id

        # 让 started_at 变 stale
        from sqlalchemy import update

        from reqpilot.infrastructure.database.models.review_run import ReviewRunRecord

        with uow_factory() as uow:
            uow._session.execute(
                update(ReviewRunRecord)
                .where(ReviewRunRecord.id == rid)
                .values(processing_started_at=datetime.now(UTC) - timedelta(minutes=10))
            )
            uow._session.flush()
            uow.commit()

        # Session A: fence 获取行锁并刷新 started_at
        fence_done = threading.Event()
        b_attempted = threading.Event()
        b_result: list[object] = []

        def _session_b_claim():
            token_b = uuid4()
            b_attempted.set()
            with uow_factory() as uow:
                try:
                    result = uow.review_runs.claim_for_execution(pid, rid, token_b, _stale_before())
                    uow.commit()
                    b_result.append(result)
                except Exception as exc:
                    uow.rollback()
                    b_result.append(exc)

        with uow_factory() as uow_a:
            # 获取行锁
            fenced = uow_a.review_runs.fence_execution_lease(pid, rid, token_a)
            assert fenced is not None

            # 启动 Session B claim（它将被行锁阻塞）
            t_b = threading.Thread(target=_session_b_claim)
            t_b.start()

            # 等待 B 尝试 claim
            assert b_attempted.wait(timeout=10)

            # 短暂等待确保 B 在等锁
            import time

            time.sleep(0.5)

            # A commit 释放行锁——此时 started_at 已被刷新
            uow_a.commit()
            fence_done.set()

        t_b.join(timeout=15)

        # B 应该失败——因为 fence 刷新了 started_at，claim 判定为 non-stale
        assert len(b_result) == 1
        assert isinstance(b_result[0], IllegalStateTransitionError)

        # token 仍为 A
        with uow_factory() as uow:
            run = uow.review_runs.get_by_id(pid, rid)
            assert run.processing_token == token_a
