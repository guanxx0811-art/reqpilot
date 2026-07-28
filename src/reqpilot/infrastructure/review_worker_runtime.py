"""P5-B4-I5 Worker runtime — 生产级 composition root。

管理 PostgresSaver、SQLAlchemy engine、graph、services 的生命周期。
不依赖 FastAPI。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.ai.graph.checkpointer_adapter import (
    normalize_postgres_dsn,
    open_postgres_checkpointer,
    setup_postgres_checkpointer,
)
from reqpilot.ai.graph.review_workflow import build_review_workflow
from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionService,
)
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunService,
)
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractRequirementCandidatesService,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistRequirementCandidatesService,
)
from reqpilot.application.review.prepare_review_evidence_service import (
    PrepareReviewEvidenceService,
)
from reqpilot.application.review.review_worker import ReviewWorkflowWorker
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import (
    ReviewWorkflowService,
)
from reqpilot.infrastructure.config import Settings, get_settings
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


@contextmanager
def build_worker_runtime(
    settings: Settings | None = None,
) -> Iterator[ReviewWorkflowWorker]:
    """构建并管理 Worker 运行时资源生命周期。

    启动时：engine → sessionmaker → PostgresSaver setup + open →
    graph + services → Worker。
    退出时：Worker.stop() → saver close → engine.dispose()。
    """
    if settings is None:
        settings = get_settings()

    engine = create_engine(settings.database_url, future=True)
    session_factory: sessionmaker[Session] = sessionmaker(
        bind=engine,
        class_=Session,
        future=True,
    )

    def uow_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    stale_td = timedelta(seconds=settings.worker_stale_timeout)

    prepare_evidence = PrepareReviewEvidenceService(
        uow_factory=uow_factory,
        orchestrated_retrieval_service=None,  # type: ignore[arg-type]
    )
    extract_svc = ExtractRequirementCandidatesService(
        prepare_review_evidence_service=prepare_evidence,
        model_gateway=None,  # type: ignore[arg-type]
    )
    persist_svc = PersistRequirementCandidatesService(uow_factory=uow_factory)
    execute_svc = ExecuteReviewRunService(
        uow_factory=uow_factory,
        extract_service=extract_svc,
        persist_service=persist_svc,
        stale_timeout=stale_td,
    )
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)

    normalized_dsn = normalize_postgres_dsn(settings.database_url)
    setup_postgres_checkpointer(normalized_dsn)

    with open_postgres_checkpointer(normalized_dsn) as saver:
        graph = build_review_workflow(
            execute_review_run_service=execute_svc,
            checkpointer=saver,
        )
        recovery_svc = ReviewWorkflowRecoveryService(
            uow_factory=uow_factory,
            graph=graph,
            worker_id=settings.worker_id,
            stale_timeout=stale_td,
        )
        workflow_svc = ReviewWorkflowService(
            uow_factory=uow_factory,
            graph=graph,
            execute_review_run_service=execute_svc,
            apply_decision_service=apply_svc,
            recovery_service=recovery_svc,
            worker_id=settings.worker_id,
            stale_timeout=stale_td,
        )
        worker = ReviewWorkflowWorker(
            workflow_service=workflow_svc,
            recovery_service=recovery_svc,
            uow_factory=uow_factory,
            worker_id=settings.worker_id,
            poll_interval=settings.worker_poll_interval,
            max_idle_backoff=settings.worker_max_idle_backoff,
            heartbeat_interval=settings.worker_heartbeat_interval,
            heartbeat_failure_threshold=settings.worker_heartbeat_failure_threshold,
        )
        try:
            yield worker
        finally:
            worker.stop()

    engine.dispose()
