"""SqlAlchemyModelCallRecorder——使用独立短 UoW 持久化 ModelCall。"""

from __future__ import annotations

import logging
from collections.abc import Callable

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.model_calls.entity import ModelCall

_logger = logging.getLogger(__name__)


class SqlAlchemyModelCallRecorder:
    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def record(self, model_call: ModelCall) -> None:
        try:
            uow = self._uow_factory()
            with uow:
                uow.model_calls.create(model_call)
                uow.commit()
        except Exception:
            _logger.warning("ModelCall 持久化失败（不影响业务）", exc_info=True)
