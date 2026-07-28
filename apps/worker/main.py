"""P5-B4-I5 Worker CLI — 生产级入口。

启动：
    python -m apps.worker.main
"""

from __future__ import annotations

import logging
import signal
import sys

from reqpilot.infrastructure.config import get_settings
from reqpilot.infrastructure.review_worker_runtime import build_worker_runtime

logger = logging.getLogger("reqpilot.worker")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    )
    settings = get_settings()

    with build_worker_runtime(settings) as worker:

        def _on_signal(signum: int, frame: object) -> None:
            logger.info("Received signal %s, stopping worker", signum)
            if worker is not None:
                worker.stop()

        signal.signal(signal.SIGINT, _on_signal)
        signal.signal(signal.SIGTERM, _on_signal)

        logger.info("Worker %s starting", settings.worker_id)
        try:
            worker.run_forever()
        except Exception:
            logger.exception("Worker fatal error")
            sys.exit(1)

    logger.info("Worker %s stopped", settings.worker_id)


if __name__ == "__main__":
    main()
