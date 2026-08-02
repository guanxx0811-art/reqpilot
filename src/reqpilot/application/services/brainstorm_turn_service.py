"""BrainstormTurnService——每轮头脑风暴消息处理编排。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from reqpilot.ai.skills.brainstorm_schemas import (
    BrainstormContextRef,
    ConclusionSummary,
    ProjectBasicInfo,
    RecentMessageSummary,
    RequirementBrainstormInput,
    RequirementBrainstormOutput,
)
from reqpilot.ai.skills.executor import SkillExecutionRequest, SkillExecutor
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.context_service import ContextService
from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)
from reqpilot.domain.brainstorm.conclusion_state import can_ai_overwrite
from reqpilot.domain.brainstorm.entity import BrainstormMessage, SkillRun
from reqpilot.domain.enums import (
    BrainstormMessageRole,
    ChangeSource,
    ConclusionDeltaAction,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
    ContextResourceType,
    SkillRunResultStatus,
    SkillRunStatus,
    StructuredUpdateStatus,
)
from reqpilot.domain.errors import (
    ConfirmedConclusionOverwriteForbiddenError,
    SessionArchivedError,
    SessionNotFoundError,
    SkillRunAlreadyActiveError,
    StaleSkillResultError,
    StructuredOutputInvalidError,
    StructuredRetryNotAllowedError,
    TemporarySessionContextForbiddenError,
)


class BrainstormTurnService:
    """每轮头脑风暴消息处理编排——强制经过 requirement_brainstorm Skill。"""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        executor: SkillExecutor,
        context_service: ContextService,
    ) -> None:
        self._uow_factory = uow_factory
        self._executor = executor
        self._context_service = context_service

    def execute_turn(
        self,
        session_id: UUID,
        user_content: str,
        request_id: UUID,
        generation_intent_id: UUID,
        *,
        turn_context_additions: list[dict[str, object]] | None = None,
        turn_context_exclusions: list[UUID] | None = None,
    ) -> dict[str, object]:
        """执行完整一轮头脑风暴 turn。"""
        # Phase 1: 校验 session
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
            if session.status.value == "archived":
                raise SessionArchivedError(f"Session {session_id} 已归档，不可写入")

            if session.project_id is None and turn_context_additions:
                raise TemporarySessionContextForbiddenError("临时会话不可使用项目上下文追加")

        # Phase 2: 持久化用户消息
        with self._uow_factory() as uow:
            seq = uow.brainstorm_sessions.get_next_sequence(session_id)
            fp_raw = dumps({"role": "user", "content": user_content}, sort_keys=True)
            fp = sha256(fp_raw.encode()).hexdigest()[:64]
            user_msg = BrainstormMessage(
                session_id=session_id,
                role=BrainstormMessageRole.USER,
                content=user_content,
                sequence=seq,
                request_id=request_id,
                payload_fingerprint=fp,
            )
            try:
                created_user_msg = uow.brainstorm_messages.create(user_msg)
                uow.commit()
            except Exception:
                existing = uow.brainstorm_messages.find_by_request_id(session_id, request_id)
                if existing is not None:
                    created_user_msg = existing
                    uow.commit()
                else:
                    raise

        # Phase 3: 解析上下文
        default_ctx, _has_project_access = self._context_service.resolve_default_context(session)
        effective_additions: list[dict[str, object]] = []
        excluded_ids: list[UUID] = []
        if session.project_id is not None:
            effective_additions, excluded_ids = self._context_service.resolve_turn_context(
                session,
                turn_context_additions=turn_context_additions or [],
                turn_context_exclusions=turn_context_exclusions or [],
            )

        # Phase 4: 构建 Skill 输入
        recent_history = self._build_recent_history(session_id, exclude_msg_id=None)
        current_conclusions = self._build_conclusion_summaries(session_id)
        project_info = self._build_project_info(session)

        doc_excerpts: list[str] = []
        req_snapshots: list[str] = []
        if default_ctx and session.project_id is not None:
            excerpts = self._context_service.load_context_excerpts(list(default_ctx))
            for entry in excerpts:
                excerpt = entry.get("excerpt", "")
                if isinstance(excerpt, str):
                    rt = entry.get("resource_type", "")
                    if rt == ContextResourceType.PROJECT_DOCUMENT.value:
                        doc_excerpts.append(excerpt)
                    else:
                        req_snapshots.append(excerpt)

        skill_input = RequirementBrainstormInput(
            session_id=session_id,
            session_mode=session.mode.value,
            bound_project_id=session.project_id,
            current_user_message=user_content,
            recent_message_history=recent_history,
            current_conclusions=current_conclusions,
            default_context_refs=[
                BrainstormContextRef(
                    resource_type=sel.resource_type.value,
                    resource_id=sel.resource_id,
                    resource_version_id=sel.resource_version_id,
                    display_label=sel.display_label,
                )
                for sel in (list(default_ctx) if default_ctx else [])
            ],
            turn_context_additions=[
                BrainstormContextRef.model_validate(add) for add in effective_additions
            ]
            if effective_additions
            else [],
            turn_context_exclusions=excluded_ids,
            project_basic_info=project_info,
            selected_document_excerpts=doc_excerpts,
            selected_requirement_snapshots=req_snapshots,
            skill_version="1.0.0",
            prompt_version="1.0.0",
            generation_intent_id=generation_intent_id,
        )

        # Phase 5: SkillRun 执行（直接使用 executor）
        skill_run, exec_output = self._execute_skill(
            session_id=session_id,
            skill_input=skill_input,
            request_id=uuid4(),
            generation_intent_id=generation_intent_id,
        )

        # Phase 6: 保存 assistant message
        assistant_msg: BrainstormMessage | None = None
        if skill_run.status == SkillRunStatus.SUCCEEDED and exec_output is not None:
            with self._uow_factory() as uow:
                seq2 = uow.brainstorm_sessions.get_next_sequence(session_id)
                am = BrainstormMessage(
                    session_id=session_id,
                    role=BrainstormMessageRole.ASSISTANT,
                    content=exec_output.assistant_reply,
                    sequence=seq2,
                    request_id=uuid4(),
                    payload_fingerprint="",
                )
                assistant_msg = uow.brainstorm_messages.create(am)
                uow.commit()

        # Phase 7 & 8: 校验 + 原子应用 structured_delta
        structured_update_status = StructuredUpdateStatus.SKIPPED
        conclusion_updates: list[dict[str, object]] = []
        if skill_run.status == SkillRunStatus.SUCCEEDED and exec_output is not None:
            try:
                self._validate_delta(exec_output.structured_delta, session_id)
                conclusion_updates = self._apply_delta(
                    exec_output.structured_delta, session_id, skill_run.id
                )
                structured_update_status = StructuredUpdateStatus.APPLIED
            except (StructuredOutputInvalidError, ConfirmedConclusionOverwriteForbiddenError):
                structured_update_status = StructuredUpdateStatus.FAILED

        return {
            "user_message": created_user_msg,
            "assistant_message": assistant_msg,
            "skill_run": skill_run,
            "structured_update_status": structured_update_status.value,
            "conclusion_updates": conclusion_updates,
        }

    def retry_structured_extraction(
        self,
        session_id: UUID,
        original_run_id: UUID,
        request_id: UUID,
        generation_intent_id: UUID,
    ) -> dict[str, object]:
        """结构化整理单独重试——不重复 user message、不重复 assistant message。"""
        with self._uow_factory() as uow:
            original_run = uow.skill_runs.get_by_id(original_run_id)
            if original_run is None:
                raise StructuredRetryNotAllowedError(f"SkillRun {original_run_id} 不存在")
            if original_run.status != SkillRunStatus.SUCCEEDED:
                raise StructuredRetryNotAllowedError(
                    f"SkillRun {original_run_id} 状态为 {original_run.status.value}，不可重试"
                )

            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

        current_conclusions = self._build_conclusion_summaries(session_id)
        project_info = self._build_project_info(session)

        skill_input = RequirementBrainstormInput(
            session_id=session_id,
            session_mode=session.mode.value,
            bound_project_id=session.project_id,
            current_user_message="[retry structured extraction]",
            recent_message_history=[],
            current_conclusions=current_conclusions,
            project_basic_info=project_info,
            skill_version="1.0.0",
            prompt_version="1.0.0",
            generation_intent_id=generation_intent_id,
        )

        skill_run, exec_output = self._execute_skill(
            session_id=session_id,
            skill_input=skill_input,
            request_id=request_id,
            generation_intent_id=generation_intent_id,
        )

        structured_update_status = StructuredUpdateStatus.SKIPPED
        conclusion_updates: list[dict[str, object]] = []
        if skill_run.status == SkillRunStatus.SUCCEEDED and exec_output is not None:
            try:
                self._validate_delta(exec_output.structured_delta, session_id)
                conclusion_updates = self._apply_delta(
                    exec_output.structured_delta, session_id, skill_run.id
                )
                structured_update_status = StructuredUpdateStatus.APPLIED
            except (StructuredOutputInvalidError, ConfirmedConclusionOverwriteForbiddenError):
                structured_update_status = StructuredUpdateStatus.FAILED

        return {
            "user_message": None,
            "assistant_message": None,
            "skill_run": skill_run,
            "structured_update_status": structured_update_status.value,
            "conclusion_updates": conclusion_updates,
        }

    # ── 内部执行 ──

    def _execute_skill(
        self,
        session_id: UUID,
        skill_input: RequirementBrainstormInput,
        request_id: UUID,
        generation_intent_id: UUID,
    ) -> tuple[SkillRun, RequirementBrainstormOutput | None]:
        """执行 Skill 并创建 SkillRun 记录——返回 SkillRun + 解析后的输出。"""
        fp = sha256(
            dumps(skill_input.model_dump(), sort_keys=True, default=str).encode()
        ).hexdigest()[:64]

        # 创建 SkillRun + 幂等/active 检查
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

            existing = uow.skill_runs.find_by_request_id(session_id, request_id)
            if existing is not None:
                if existing.payload_fingerprint == fp:
                    return existing, None  # 幂等返回
                from reqpilot.domain.errors import RequestIdPayloadConflictError

                raise RequestIdPayloadConflictError(
                    f"request_id {request_id} 已存在但 payload fingerprint 不同"
                )

            active = uow.skill_runs.find_active_by_session(session_id)
            if active is not None:
                raise SkillRunAlreadyActiveError(
                    f"Session {session_id} 已有活跃 SkillRun {active.id}"
                )

            run = SkillRun(
                session_id=session_id,
                skill_name="requirement_brainstorm",
                skill_version="1.0.0",
                prompt_version="1.0.0",
                request_id=request_id,
                generation_intent_id=generation_intent_id,
                payload_fingerprint=fp,
                status=SkillRunStatus.QUEUED,
            )
            created = uow.skill_runs.create(run)
            uow.commit()

        # 执行
        now = datetime.now(UTC)
        exec_error: str | None = None
        exec_request = SkillExecutionRequest(
            skill_name="requirement_brainstorm",
            skill_version="1.0.0",
            session_id=session_id,
            request_id=request_id,
            generation_intent_id=generation_intent_id,
            input_payload=skill_input,
        )
        try:
            exec_result = self._executor.execute(exec_request)
        except Exception as exc:
            exec_result = None
            exec_error = str(exc)
        else:
            exec_error = None

        # 更新 SkillRun + 提取输出
        with self._uow_factory() as uow:
            fresh = uow.skill_runs.get_by_id(created.id)
            if fresh is None:
                raise SessionNotFoundError(f"SkillRun {created.id} 不存在")

            newer = uow.skill_runs.find_newer_intent(session_id, generation_intent_id)
            if newer is not None:
                fresh.result_status = SkillRunResultStatus.STALE
                fresh.status = SkillRunStatus.FAILED
                fresh.completed_at = datetime.now(UTC)
                uow.skill_runs.update(fresh)
                uow.commit()
                raise StaleSkillResultError(
                    f"SkillRun {created.id} generation_intent_id 已被更新的 intent 取代"
                )

            if exec_result is not None and exec_result.status == SkillRunStatus.SUCCEEDED:
                fresh.status = SkillRunStatus.SUCCEEDED
                fresh.result_status = SkillRunResultStatus.VALID
                fresh.model_provider = exec_result.model_provider
                fresh.model_name = exec_result.model_name
                fresh.model_params_snapshot = {
                    "provider": exec_result.model_provider,
                    "model": exec_result.model_name,
                }
            else:
                fresh.status = SkillRunStatus.FAILED
                fresh.error_type = (
                    exec_result.error if exec_result is not None else exec_error
                )
            fresh.started_at = now
            fresh.completed_at = datetime.now(UTC)
            fresh.latency_ms = int((fresh.completed_at - now).total_seconds() * 1000)

            updated = uow.skill_runs.update(fresh)
            uow.commit()

        output: RequirementBrainstormOutput | None = None
        if (
            exec_result is not None
            and exec_result.output_payload is not None
            and isinstance(exec_result.output_payload, RequirementBrainstormOutput)
        ):
            output = exec_result.output_payload

        return updated, output

    # ── helpers ──

    def _build_recent_history(
        self, session_id: UUID, exclude_msg_id: UUID | None
    ) -> list[RecentMessageSummary]:
        with self._uow_factory() as uow:
            messages = uow.brainstorm_messages.list_by_session(session_id)
        recent = [m for m in messages if exclude_msg_id is None or m.id != exclude_msg_id][-20:]
        return [RecentMessageSummary(role=m.role.value, content=m.content[:500]) for m in recent]

    def _build_conclusion_summaries(self, session_id: UUID) -> list[ConclusionSummary]:
        with self._uow_factory() as uow:
            items = uow.conclusion_items.list_by_session(session_id)
        return [
            ConclusionSummary(
                item_id=item.id,
                category=item.category.value,
                content=item.content[:300],
                status=item.status.value,
            )
            for item in items
        ]

    def _build_project_info(self, session: object) -> ProjectBasicInfo | None:
        pid = getattr(session, "project_id", None)
        if pid is None:
            return None
        with self._uow_factory() as uow:
            try:
                project = uow.projects.get_by_id(pid)
                if project is not None and not getattr(project, "is_deleted", False):
                    return ProjectBasicInfo(
                        project_id=pid,
                        project_name=getattr(project, "name", ""),
                        project_description=getattr(project, "description", None),
                    )
            except Exception:
                pass
        return None

    def _validate_delta(self, delta: object, session_id: UUID) -> None:
        """校验 structured_delta 的业务规则。"""
        from reqpilot.ai.skills.brainstorm_schemas import StructuredDelta

        if not isinstance(delta, StructuredDelta):
            raise StructuredOutputInvalidError("structured_delta 类型不正确")

        with self._uow_factory() as uow:
            for action in delta.actions:
                if action.action in (
                    ConclusionDeltaAction.NO_CHANGE,
                    ConclusionDeltaAction.ADD,
                ):
                    continue
                if action.target_item_id is None:
                    raise StructuredOutputInvalidError(
                        f"Action {action.action.value} 需要 target_item_id"
                    )
                item = uow.conclusion_items.get_by_id(action.target_item_id)
                if item is None:
                    raise StructuredOutputInvalidError(
                        f"target_item_id {action.target_item_id} 不存在"
                    )
                if action.action in (
                    ConclusionDeltaAction.PROPOSE_UPDATE,
                    ConclusionDeltaAction.PROPOSE_DELETE,
                    ConclusionDeltaAction.MARK_CLARIFICATION,
                ):
                    if not can_ai_overwrite(item.status):
                        if action.action not in (
                            ConclusionDeltaAction.PROPOSE_UPDATE,
                            ConclusionDeltaAction.PROPOSE_DELETE,
                        ):
                            continue
                        # confirmed → can only propose, not directly overwrite
                        continue  # proposal handled in _apply_delta

    def _apply_delta(
        self, delta: object, session_id: UUID, skill_run_id: UUID
    ) -> list[dict[str, object]]:
        """原子应用 structured delta——创建 items + revisions。"""
        from reqpilot.ai.skills.brainstorm_schemas import StructuredDelta

        if not isinstance(delta, StructuredDelta):
            return []

        updates: list[dict[str, object]] = []
        with self._uow_factory() as uow:
            for idx, action in enumerate(delta.actions):
                if action.action == ConclusionDeltaAction.NO_CHANGE:
                    continue
                if action.action == ConclusionDeltaAction.ADD:
                    item = StructuredConclusionItem(
                        session_id=session_id,
                        category=action.category,
                        content=action.content,
                        status=action.status,
                        assumptions_marker=action.assumptions_marker,
                        sort_order=idx,
                    )
                    created_item = uow.conclusion_items.create(item)
                    rev = StructuredConclusionRevision(
                        item_id=created_item.id,
                        revision_number=1,
                        content_snapshot=action.content,
                        status_snapshot=action.status,
                        change_source=ChangeSource.AI_EXTRACTION,
                        proposed_by="ai",
                        change_reason=action.reason,
                        resolution_status=ConclusionRevisionStatus.ADOPTED,
                    )
                    uow.conclusion_revisions.create(rev)
                    created_item.current_revision_number = 1
                    uow.conclusion_items.update(created_item, expected_row_version=0)
                    updates.append(
                        {
                            "item_id": str(created_item.id),
                            "category": action.category.value,
                            "action": "add",
                            "status": action.status.value,
                        }
                    )
                elif action.action in (
                    ConclusionDeltaAction.PROPOSE_UPDATE,
                    ConclusionDeltaAction.PROPOSE_DELETE,
                    ConclusionDeltaAction.MARK_CLARIFICATION,
                    ConclusionDeltaAction.RESOLVE_CLARIFICATION,
                ):
                    if action.target_item_id is None:
                        continue
                    existing = uow.conclusion_items.get_by_id(action.target_item_id)
                    if existing is None:
                        continue
                    if can_ai_overwrite(existing.status):
                        new_rev_num = existing.current_revision_number + 1
                        rev = StructuredConclusionRevision(
                            item_id=existing.id,
                            revision_number=new_rev_num,
                            content_snapshot=action.content or existing.content,
                            status_snapshot=existing.status,
                            change_source=ChangeSource.AI_EXTRACTION,
                            proposed_by="ai",
                            change_reason=action.reason,
                            resolution_status=ConclusionRevisionStatus.ADOPTED,
                        )
                        uow.conclusion_revisions.create(rev)
                        if action.content:
                            existing.content = action.content
                        existing.current_revision_number = new_rev_num
                        if action.action == ConclusionDeltaAction.MARK_CLARIFICATION:
                            existing.status = ConclusionItemStatus.NEEDS_CLARIFICATION
                        uow.conclusion_items.update(
                            existing, expected_row_version=existing.row_version
                        )
                        updates.append(
                            {
                                "item_id": str(existing.id),
                                "category": existing.category.value,
                                "action": action.action.value,
                                "status": existing.status.value,
                            }
                        )
                    else:
                        new_rev_num = existing.current_revision_number + 1
                        rev = StructuredConclusionRevision(
                            item_id=existing.id,
                            revision_number=new_rev_num,
                            content_snapshot=action.content or existing.content,
                            status_snapshot=existing.status,
                            change_source=ChangeSource.AI_EXTRACTION,
                            proposed_by="ai",
                            change_reason=action.reason,
                            resolution_status=ConclusionRevisionStatus.PROPOSED,
                        )
                        uow.conclusion_revisions.create(rev)
                        updates.append(
                            {
                                "item_id": str(existing.id),
                                "category": existing.category.value,
                                "action": "proposal",
                                "revision_number": new_rev_num,
                            }
                        )
            uow.commit()
        return updates
