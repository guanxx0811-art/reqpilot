"""Fake Work Order AI Review Worker——重用现有 durable queue 和 claim 机制。

用法：
    uv run --default-index https://pypi.org/simple python -m apps.worker.fake_work_order_worker

不依赖模型网关、LangGraph 或 Qdrant。
重用现有 review_runs / review_workflow_executions 表。
通过 SELECT FOR UPDATE SKIP LOCKED 获取 QUEUED 任务，执行 fake 评审。
"""

from __future__ import annotations

import logging
import signal
import time

from reqpilot.infrastructure.config import get_settings
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.session import get_default_factory
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

logging.basicConfig(level=logging.INFO, format="%(asctime)s [fake-wo-worker] %(message)s")
logger = logging.getLogger(__name__)

_stop_requested = False


def _handle_stop(_signum: int, _frame: object) -> None:
    global _stop_requested
    _stop_requested = True
    logger.info("收到停止信号，完成当前任务后退出……")


def run_forever(poll_interval: float = 2.0) -> None:
    """主循环：轮询 QUEUED 任务并执行 fake 评审。"""
    from reqpilot.application.services.work_order_ai_service import WorkOrderAIService

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    _ = get_settings()  # validate config exists
    factory = get_default_factory()

    # 构造 service：每个任务用独立 UoW
    svc = WorkOrderAIService(
        uow_factory=lambda: SqlAlchemyUnitOfWork(factory),
        version_repo=SqlAlchemyDocumentVersionRepository(
            factory()
        ),  # version_repo 只在 get_document_versions 中使用，用独立 session
    )

    logger.info("Fake Work Order Worker 已启动，轮询间隔 %.1fs", poll_interval)

    while not _stop_requested:
        try:
            result = svc.execute_pending_work_order_review()
            if result is not None:
                logger.info(
                    "执行完成 review_run=%s we=%s requirements=%d",
                    str(result.review_run_id)[:8],
                    str(result.workflow_execution_id)[:8],
                    result.requirements_count,
                )
                continue  # 立即检查下一个
            # 无排队任务，等待
            time.sleep(poll_interval)
        except Exception:
            logger.exception("执行失败，继续轮询")
            time.sleep(poll_interval)

    logger.info("Fake Work Order Worker 已退出")


if __name__ == "__main__":
    run_forever()
