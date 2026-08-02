"""SkillRunService——Skill 执行编排、幂等、取消与迟到结果拒绝。

10B1-A 使用 FakeModelGateway。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from json import dumps
from uuid import UUID

from pydantic import BaseModel

from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutor
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.entity import SkillRun
from reqpilot.domain.brainstorm.state import CANCELLABLE_STATUSES
from reqpilot.domain.enums import SkillRunResultStatus, SkillRunStatus
from reqpilot.domain.errors import (
    RequestIdPayloadConflictError,
    SessionNotFoundError,
    SkillRunAlreadyActiveError,
    SkillRunNotCancellableError,
    SkillRunNotFoundError,
    StaleSkillResultError,
)


def _fingerprint(payload: BaseModel) -> str:
    """计算 JSON dump 后的 SHA-256 前 64 字符作为 payload fingerprint。"""
    raw = dumps(payload.model_dump(), sort_keys=True, default=str)
    return sha256(raw.encode()).hexdigest()[:64]


class SkillRunService:
    """Skill 执行编排服务。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        executor: SkillExecutor,
    ) -> None:
        self._uow_factory = uow_factory
        self._executor = executor

    def start_run(
        self,
        session_id: UUID,
        skill_name: str,
        skill_version: str,
        prompt_version: str,
        request_id: UUID,
        generation_intent_id: UUID,
        input_payload: BaseModel,
    ) -> SkillRun:
        """启动一次 Skill 执行——幂等、单会话互斥、迟到结果拒绝。"""
        fp = _fingerprint(input_payload)

        with self._uow_factory() as uow:
            # 1. 验证 session 存在
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

            # 2. 幂等检查
            existing = uow.skill_runs.find_by_request_id(session_id, request_id)
            if existing is not None:
                if existing.payload_fingerprint == fp:
                    return existing
                raise RequestIdPayloadConflictError(
                    f"request_id {request_id} 已存在但 payload fingerprint 不同"
                )

            # 3. 活跃检查
            active = uow.skill_runs.find_active_by_session(session_id)
            if active is not None:
                raise SkillRunAlreadyActiveError(
                    f"Session {session_id} 已有活跃 SkillRun {active.id}"
                )

            # 4. 创建 SkillRun（QUEUED）
            run = SkillRun(
                session_id=session_id,
                skill_name=skill_name,
                skill_version=skill_version,
                prompt_version=prompt_version,
                request_id=request_id,
                generation_intent_id=generation_intent_id,
                payload_fingerprint=fp,
                status=SkillRunStatus.QUEUED,
            )
            created = uow.skill_runs.create(run)
            uow.commit()

        # 5. 执行（在 UoW 外，避免长事务）
        now = datetime.now(UTC)
        exec_request = SkillExecutionRequest(
            skill_name=skill_name,
            skill_version=skill_version,
            session_id=session_id,
            request_id=request_id,
            generation_intent_id=generation_intent_id,
            input_payload=input_payload,
        )
        try:
            exec_result = self._executor.execute(exec_request)
        except Exception as exc:
            exec_result = None
            exec_error = str(exc)

        # 6. 更新 SkillRun 结果
        with self._uow_factory() as uow:
            fresh = uow.skill_runs.get_by_id(created.id)
            if fresh is None:
                raise SkillRunNotFoundError(f"SkillRun {created.id} 不存在")

            # 迟到结果拒绝：检查是否有更新的 intent
            newer = uow.skill_runs.find_newer_intent(session_id, generation_intent_id)
            if newer is not None:
                # 当前 run 标记为 STALE
                fresh.result_status = SkillRunResultStatus.STALE
                fresh.status = SkillRunStatus.FAILED
                fresh.completed_at = datetime.now(UTC)
                uow.skill_runs.update(fresh)
                uow.commit()
                raise StaleSkillResultError(
                    f"SkillRun {created.id} 的 generation_intent_id 已被更新的 intent 取代"
                )

            # 检查是否已取消
            if fresh.status == SkillRunStatus.CANCELLED:
                fresh.result_status = SkillRunResultStatus.CANCELLED
                fresh.completed_at = datetime.now(UTC)
                uow.skill_runs.update(fresh)
                uow.commit()
                return fresh

            # 正常更新结果
            if exec_result is not None:
                if exec_result.status == SkillRunStatus.SUCCEEDED:
                    fresh.status = SkillRunStatus.SUCCEEDED
                    fresh.result_status = SkillRunResultStatus.VALID
                else:
                    fresh.status = SkillRunStatus.FAILED
                    fresh.error_type = exec_result.error
            else:
                fresh.status = SkillRunStatus.FAILED
                fresh.error_type = exec_error

            if exec_result is not None:
                fresh.model_provider = exec_result.model_provider or None
                fresh.model_name = exec_result.model_name or None
            else:
                fresh.model_provider = None
                fresh.model_name = None
            fresh.model_params_snapshot = {
                "provider": fresh.model_provider,
                "model": fresh.model_name,
            }
            fresh.started_at = now
            fresh.completed_at = datetime.now(UTC)
            fresh.latency_ms = int((fresh.completed_at - now).total_seconds() * 1000)

            updated = uow.skill_runs.update(fresh)
            uow.commit()
            return updated

    def get_run(self, run_id: UUID) -> SkillRun:
        """获取 SkillRun。"""
        with self._uow_factory() as uow:
            run = uow.skill_runs.get_by_id(run_id)
            if run is None:
                raise SkillRunNotFoundError(f"SkillRun {run_id} 不存在")
            return run

    def cancel_run(self, run_id: UUID) -> SkillRun:
        """取消 SkillRun。"""
        with self._uow_factory() as uow:
            run = uow.skill_runs.get_by_id(run_id)
            if run is None:
                raise SkillRunNotFoundError(f"SkillRun {run_id} 不存在")

            if run.status not in CANCELLABLE_STATUSES:
                raise SkillRunNotCancellableError(
                    f"SkillRun {run_id} 当前状态 {run.status.value} 不可取消"
                )

            run.status = SkillRunStatus.CANCELLED
            run.result_status = SkillRunResultStatus.CANCELLED
            run.completed_at = datetime.now(UTC)
            updated = uow.skill_runs.update(run)
            uow.commit()
            return updated
