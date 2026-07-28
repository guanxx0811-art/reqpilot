"""P5-B4-I5 Worker CLI — 独立同步 Worker 进程。

启动：
    python -m apps.worker.main

不启动 FastAPI，不使用 BackgroundTasks。
"""

from __future__ import annotations

import logging
import signal
import sys
from datetime import timedelta

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.ai.graph.checkpointer_adapter import setup_postgres_checkpointer
from reqpilot.ai.graph.review_workflow import build_review_workflow
from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionService,
)
from reqpilot.application.review.execute_review_run_service import (
    ExecuteReviewRunService,
)
from reqpilot.application.review.review_worker import ReviewWorkflowWorker
from reqpilot.application.review.review_workflow_recovery_service import (
    ReviewWorkflowRecoveryService,
)
from reqpilot.application.review.review_workflow_service import ReviewWorkflowService
from reqpilot.infrastructure.config import Settings, get_settings
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

logger = logging.getLogger("reqpilot.worker")


def _build_worker(settings: Settings) -> ReviewWorkflowWorker:
    """中性 composition root——不依赖 FastAPI。"""
    engine = create_engine(settings.database_url, future=True)
    session_factory: sessionmaker[Session] = sessionmaker(
        bind=engine,
        class_=Session,
        future=True,
    )

    def uow_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    from reqpilot.ai.graph.checkpointer_adapter import normalize_postgres_dsn

    normalized_dsn = normalize_postgres_dsn(settings.database_url)
    setup_postgres_checkpointer(normalized_dsn)

    stale_td = timedelta(seconds=settings.worker_stale_timeout)
    execute_svc = ExecuteReviewRunService(
        uow_factory=uow_factory,
        extract_service=None,  # type: ignore[arg-type]
        persist_service=None,  # type: ignore[arg-type]
        stale_timeout=stale_td,
    )
    apply_svc = ApplyHumanReviewDecisionService(uow_factory)
    graph = build_review_workflow(
        execute_review_run_service=execute_svc,
        checkpointer=InMemorySaver(),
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

    return ReviewWorkflowWorker(
        workflow_service=workflow_svc,
        recovery_service=recovery_svc,
        worker_id=settings.worker_id,
        poll_interval=settings.worker_poll_interval,
        max_idle_backoff=settings.worker_max_idle_backoff,
        heartbeat_interval=settings.worker_heartbeat_interval,
        heartbeat_failure_threshold=settings.worker_heartbeat_failure_threshold,
    )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    )
    settings = get_settings()
    worker = _build_worker(settings)

    def _on_signal(signum: int, frame: object) -> None:
        logger.info("Received signal %s, stopping worker", signum)
        worker.stop()

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    logger.info("Worker %s starting", settings.worker_id)
    try:
        worker.run_forever()
    except Exception:
        logger.exception("Worker fatal error")
        sys.exit(1)
    finally:
        worker.stop()
    logger.info("Worker %s stopped", settings.worker_id)


if __name__ == "__main__":
    main()
