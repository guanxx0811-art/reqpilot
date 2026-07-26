"""ReviewRun Repository 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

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


class TestReviewRunCreate:
    def test_create_without_sources(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = ReviewRun(project_id=p.id, review_goal="测试评审")
            created = uow.review_runs.create(run, [])
            uow.commit()
            assert created.id == run.id
            assert created.status is ReviewRunStatus.PENDING

    def test_create_with_sources(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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

            run2 = ReviewRun(project_id=p.id)
            src = ReviewRunSource(
                project_id=p.id,
                review_run_id=run2.id,
                document_id=doc.id,
                document_version_id=dv.id,
                ordinal=0,
            )
            created2 = uow.review_runs.create(run2, [src])
            uow.commit()

            sources = uow.review_runs.list_sources(p.id, created2.id)
            assert len(sources) == 1
            assert sources[0].document_version_id == dv.id
            assert sources[0].ordinal == 0

    def test_list_by_project(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            result = uow.review_runs.list_by_project(p.id)
            assert len(result) >= 2

    def test_project_isolation(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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
    def test_claim_pending(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            claimed = uow.review_runs.claim_for_execution(
                p.id, run.id, token, _stale_before()
            )
            uow.commit()
            assert claimed.status is ReviewRunStatus.RUNNING
            assert claimed.processing_token == token

    def test_claim_sets_started_at(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            claimed = uow.review_runs.claim_for_execution(
                p.id, run.id, uuid4(), _stale_before()
            )
            uow.commit()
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
                uow.review_runs.claim_for_execution(
                    p.id, run.id, uuid4(), _stale_before()
                )

    def test_claim_failed_retry(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            token = uuid4()
            uow.review_runs.claim_for_execution(p.id, run.id, token, _stale_before())
            uow.commit()
            uow.review_runs.fail(p.id, run.id, token, "test_error", "test failure")
            uow.commit()
            new_token = uuid4()
            retried = uow.review_runs.claim_for_execution(
                p.id, run.id, new_token, _stale_before()
            )
            uow.commit()
            assert retried.status is ReviewRunStatus.RUNNING
            assert retried.processing_token == new_token
            assert retried.error_code is None

    def test_complete_terminal(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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

    def test_token_mismatch_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            uow.review_runs.claim_for_execution(p.id, run.id, uuid4(), _stale_before())
            uow.commit()
            with pytest.raises(StaleProcessingConflictError):
                uow.review_runs.complete(p.id, run.id, uuid4())

    def test_awaiting_review_flow(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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
            resumed = uow.review_runs.resume_after_human_review(p.id, run.id, token)
            uow.commit()
            assert resumed.status is ReviewRunStatus.RUNNING

    def test_get_by_id_not_found(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            assert uow.review_runs.get_by_id(p.id, uuid4()) is None
