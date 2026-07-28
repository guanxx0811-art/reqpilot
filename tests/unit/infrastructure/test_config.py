"""Worker config 验证测试。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from reqpilot.infrastructure.config import Settings


class TestWorkerConfigValidation:
    def test_valid_defaults(self):
        s = Settings()
        assert s.worker_id
        assert s.worker_poll_interval > 0

    def test_worker_id_blank_rejected(self):
        with pytest.raises(PydanticValidationError):
            Settings(worker_id="   ")

    def test_poll_interval_zero_rejected(self):
        with pytest.raises(PydanticValidationError):
            Settings(worker_poll_interval=0)

    def test_poll_interval_negative_rejected(self):
        with pytest.raises(PydanticValidationError):
            Settings(worker_poll_interval=-1)

    def test_heartbeat_interval_zero_rejected(self):
        with pytest.raises(PydanticValidationError):
            Settings(worker_heartbeat_interval=0)

    def test_failure_threshold_zero_rejected(self):
        with pytest.raises(PydanticValidationError):
            Settings(worker_heartbeat_failure_threshold=0)

    def test_max_backoff_zero_rejected(self):
        with pytest.raises(PydanticValidationError):
            Settings(worker_max_idle_backoff=0)

    def test_heartbeat_stale_valid(self):
        s = Settings(worker_heartbeat_interval=20, worker_stale_timeout=60)
        assert s.worker_stale_timeout > s.worker_heartbeat_interval
