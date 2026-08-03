"""WorkOrderGroupingService——Preview、Eligibility、Fingerprint、Confirm。"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from reqpilot.domain.brainstorm.story_entity import (
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.enums import BrainstormSessionMode, StoryStatus
from reqpilot.domain.errors import (
    NotFoundError,
    WorkOrderGroupingAdoptedVersionRequiredError,
    WorkOrderGroupingAlreadyCreatedError,
    WorkOrderGroupingDuplicateStoryError,
    WorkOrderGroupingEmptyGroupError,
    WorkOrderGroupingNoStoriesError,
    WorkOrderGroupingProjectMismatchError,
    WorkOrderGroupingRequestConflictError,
    WorkOrderGroupingSessionMismatchError,
    WorkOrderGroupingStaleError,
    WorkOrderGroupingStoryDiscardedError,
    WorkOrderGroupingStoryNotConfirmedError,
    WorkOrderGroupingStoryNotFoundError,
    WorkOrderGroupingTemporarySessionError,
)
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.domain.work_orders.snapshot_entity import (
    SourceRefSnapshotItem,
    SourceRefsSnapshot,
    StorySnapshotPayload,
    WorkOrderStorySnapshot,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


class _StoryGroupingSummary:
    """Preview 中的单条 Story 摘要。"""

    def __init__(
        self,
        story_id: UUID,
        story_number: int,
        title: str,
        status: str,
        adopted_version_id: UUID,
        version_number: int,
        contains_assumptions: bool,
    ) -> None:
        self.story_id = story_id
        self.story_number = story_number
        self.title = title
        self.status = status
        self.adopted_version_id = adopted_version_id
        self.version_number = version_number
        self.contains_assumptions = contains_assumptions


class _WorkOrderGroupPreview:
    """单个分组预览——不持久化。"""

    def __init__(
        self,
        group_key: str,
        suggested_title: str,
        suggested_description: str,
        story_ids: list[UUID],
        story_summaries: list[_StoryGroupingSummary],
        acceptance_criteria_preview: list[str],
        assumptions_warning: bool,
        source_version_ids: list[UUID],
    ) -> None:
        self.group_key = group_key
        self.suggested_title = suggested_title
        self.suggested_description = suggested_description
        self.story_ids = story_ids
        self.story_summaries = story_summaries
        self.acceptance_criteria_preview = acceptance_criteria_preview
        self.assumptions_warning = assumptions_warning
        self.source_version_ids = source_version_ids


class WorkOrderGroupingPreview:
    """分组预览整体——不持久化，纯计算。"""

    def __init__(
        self,
        session_id: UUID,
        project_id: UUID,
        selected_story_ids: list[UUID],
        strategy: str,
        groups: list[_WorkOrderGroupPreview],
        warnings: list[str],
        source_fingerprint: str,
    ) -> None:
        self.session_id = session_id
        self.project_id = project_id
        self.selected_story_ids = selected_story_ids
        self.strategy = strategy
        self.groups = groups
        self.warnings = warnings
        self.source_fingerprint = source_fingerprint


class WorkOrderGroupingService:
    """Preview 和 Confirm 编排——不调用模型，不复用 WorkOrderService。"""

    def __init__(
        self,
        uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    ) -> None:
        self._uow_factory = uow_factory

    # ── Preview ──

    def build_preview(
        self,
        session_id: UUID,
        story_ids: list[UUID],
        strategy: str = "one_story_per_work_order",
    ) -> WorkOrderGroupingPreview:
        if strategy != "one_story_per_work_order":
            raise ValueError(f"Unsupported strategy: {strategy}")

        if not story_ids:
            raise WorkOrderGroupingNoStoriesError("至少需要选择一个 Story")

        uow = self._uow_factory()
        with uow:
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise NotFoundError(f"Session {session_id} 不存在")
            if session.mode == BrainstormSessionMode.EXPLORATORY:
                raise WorkOrderGroupingTemporarySessionError(
                    "临时会话不能创建 WorkOrder，请先绑定项目"
                )
            if session.project_id is None:
                raise WorkOrderGroupingTemporarySessionError("会话未绑定项目，不能创建 WorkOrder")

            project_id = session.project_id
            stories = self._load_and_validate_stories(uow, session_id, project_id, story_ids)

            if not stories:
                raise WorkOrderGroupingNoStoriesError("没有符合条件的 Story")

            # Sort by story_number
            stories.sort(key=lambda s: s.story_number)

            # Load adopted versions
            stories_with_versions: list[tuple[UserStory, UserStoryVersion]] = []
            for story in stories:
                version = self._load_adopted_version(uow, story)
                stories_with_versions.append((story, version))

            # Build groups
            groups: list[_WorkOrderGroupPreview] = []
            all_warnings: list[str] = []
            for idx, (story, version) in enumerate(stories_with_versions):
                group_key = f"group-{idx + 1:03d}"
                suggested_title = version.title
                suggested_description = _build_original_requirement(version)
                summary = _StoryGroupingSummary(
                    story_id=story.id,
                    story_number=story.story_number,
                    title=version.title,
                    status=story.status.value,
                    adopted_version_id=version.id,
                    version_number=version.version_number,
                    contains_assumptions=story.contains_assumptions,
                )
                ac_preview = list(version.acceptance_criteria)
                assumptions_warning = story.contains_assumptions
                if assumptions_warning:
                    all_warnings.append(f"US-{story.story_number:03d} 包含 AI 假设，请检查后再确认")

                groups.append(
                    _WorkOrderGroupPreview(
                        group_key=group_key,
                        suggested_title=suggested_title,
                        suggested_description=suggested_description,
                        story_ids=[story.id],
                        story_summaries=[summary],
                        acceptance_criteria_preview=ac_preview,
                        assumptions_warning=assumptions_warning,
                        source_version_ids=[version.id],
                    )
                )

            fingerprint = _compute_source_fingerprint(stories, strategy)

            return WorkOrderGroupingPreview(
                session_id=session_id,
                project_id=project_id,
                selected_story_ids=[s.id for s in stories],
                strategy=strategy,
                groups=groups,
                warnings=all_warnings,
                source_fingerprint=fingerprint,
            )

    # ── Eligibility ──

    def _load_and_validate_stories(
        self,
        uow: SqlAlchemyUnitOfWork,
        session_id: UUID,
        project_id: UUID,
        story_ids: list[UUID],
    ) -> list[UserStory]:
        """加载并校验 Story eligibility——逐条 get_by_id 避免被 exclude_discarded 过滤。"""
        selected: list[UserStory] = []
        for sid in story_ids:
            story = uow.user_stories.get_by_id(sid, project_id=None)
            if story is None:
                raise WorkOrderGroupingStoryNotFoundError(f"Story {sid} 不存在")
            if story.session_id != session_id:
                raise WorkOrderGroupingSessionMismatchError(
                    f"Story {sid} 不属于 session {session_id}"
                )
            if story.project_id != project_id:
                raise WorkOrderGroupingProjectMismatchError(f"Story {sid} 项目归属不一致")

            self._check_eligibility(story)
            selected.append(story)

        return selected

    @staticmethod
    def _check_eligibility(story: UserStory) -> None:
        """单条 Story 资格校验——抛出对应异常。"""
        if story.discarded_at is not None:
            raise WorkOrderGroupingStoryDiscardedError(f"Story {story.id} 已废弃")
        if story.status != StoryStatus.CONFIRMED:
            raise WorkOrderGroupingStoryNotConfirmedError(
                f"Story {story.id} status={story.status.value}，需要 confirmed"
            )
        if story.adopted_version_id is None:
            raise WorkOrderGroupingAdoptedVersionRequiredError(
                f"Story {story.id} 无 adopted version"
            )

    def _load_adopted_version(
        self, uow: SqlAlchemyUnitOfWork, story: UserStory
    ) -> UserStoryVersion:
        assert story.adopted_version_id is not None
        version = uow.user_story_versions.get_version_for_story(story.id, story.adopted_version_id)
        if version is None:
            raise WorkOrderGroupingAdoptedVersionRequiredError(
                f"Story {story.id} adopted version {story.adopted_version_id} 不存在"
            )
        return version

    # ── Confirm ──

    def confirm_and_create(
        self,
        session_id: UUID,
        request_id: UUID,
        expected_source_fingerprint: str,
        groups: list[dict[str, object]],
    ) -> dict[str, object]:
        """原子创建 WorkOrder 和 Snapshot。

        每个 group 是一个 dict：
        - group_key: str
        - name: str
        - original_requirement: str
        - background: str | None
        - ai_review_goal: str | None
        - user_business_version: str | None
        - story_ids: list[str]

        流程：
        1. 验证 session
        2. SELECT ... FOR UPDATE 锁定 Story
        3. 锁后重新验证
        4. 原子创建 WorkOrder + Snapshot
        """
        uow = self._uow_factory()
        with uow:
            # Phase 1: Load + validate session
            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise NotFoundError(f"Session {session_id} 不存在")
            if session.mode == BrainstormSessionMode.EXPLORATORY:
                raise WorkOrderGroupingTemporarySessionError("临时会话不能创建 WorkOrder")
            if session.project_id is None:
                raise WorkOrderGroupingTemporarySessionError("会话未绑定项目")
            project_id = session.project_id

            # Collect all story_ids from groups
            all_request_story_ids: list[UUID] = []
            for group in groups:
                raw_ids = group["story_ids"]
                if isinstance(raw_ids, list):
                    for sid in raw_ids:
                        if isinstance(sid, str):
                            all_request_story_ids.append(UUID(sid))
                        elif isinstance(sid, UUID):
                            all_request_story_ids.append(sid)

            if not all_request_story_ids:
                raise WorkOrderGroupingNoStoriesError("没有 Story")

            # Validate groups: exactly-once
            self._validate_groups_exactly_once(all_request_story_ids, groups)

            # ── Phase 1.5: 请求级幂等检查（在锁之前，避免不必要锁定）───
            request_payload_fp = _compute_request_fingerprint(all_request_story_ids, groups)
            existing_snaps = uow.work_order_story_snapshots.find_by_request_id(request_id)
            if existing_snaps:
                stored_fp = (
                    existing_snaps[0].request_payload_fingerprint if existing_snaps else None
                )
                if stored_fp and stored_fp == request_payload_fp:
                    # 相同 request_id + 相同 payload → replay
                    replay_result = _build_replay_result(list(existing_snaps), request_id)
                    uow.commit()
                    return replay_result
                # 相同 request_id + 不同 payload → 冲突
                raise WorkOrderGroupingRequestConflictError(
                    f"request_id {request_id} 已有不同的 payload"
                )

            # Phase 2: Lock stories with FOR UPDATE
            stories = self._lock_and_validate_stories(
                uow, session_id, project_id, all_request_story_ids
            )
            stories.sort(key=lambda s: s.id)

            # Phase 3: Re-validate post-lock
            self._validate_locked_stories(stories, expected_source_fingerprint)

            # Check for existing initial snapshots (concurrent dedup)
            existing = uow.work_order_story_snapshots.find_by_story_ids(
                frozenset(s.id for s in stories)
            )
            if existing:
                existing_ids = {s.story_id for s in existing}
                raise WorkOrderGroupingAlreadyCreatedError(
                    f"Story {next(iter(existing_ids))} 已创建初始 WorkOrder"
                )

            # Phase 4: Load adopted versions and source refs
            stories_with_data: list[
                tuple[UserStory, UserStoryVersion, list[UserStorySourceRef]]
            ] = []
            for story in stories:
                version = self._load_adopted_version(uow, story)
                refs = uow.user_story_source_refs.list_by_version(version.id)
                source_refs: list[UserStorySourceRef] = list(refs)
                stories_with_data.append((story, version, source_refs))

            # Phase 5: Create WorkOrders + Snapshots
            created_results: list[dict[str, object]] = []
            for group in groups:
                group_key = str(group["group_key"])
                group_story_ids_raw = group["story_ids"]
                group_story_ids: list[UUID] = []
                if isinstance(group_story_ids_raw, list):
                    for sid in group_story_ids_raw:
                        if isinstance(sid, str):
                            group_story_ids.append(UUID(sid))
                        elif isinstance(sid, UUID):
                            group_story_ids.append(sid)

                if not group_story_ids:
                    raise WorkOrderGroupingEmptyGroupError(f"Group {group_key} 没有 Story")

                # Find matching stories
                group_stories: list[
                    tuple[UserStory, UserStoryVersion, list[UserStorySourceRef]]
                ] = []
                for gid in group_story_ids:
                    for s, v, refs in stories_with_data:
                        if s.id == gid:
                            group_stories.append((s, v, refs))
                            break

                # Validate name
                name = str(group.get("name", ""))
                if not name.strip() or len(name.strip()) > 200:
                    raise ValueError(f"Group {group_key}: name 必填且 ≤200 字符")
                name = name.strip()

                original_requirement = str(group.get("original_requirement", ""))
                if not original_requirement.strip():
                    raise ValueError(f"Group {group_key}: original_requirement 必填")
                original_requirement = original_requirement.strip()

                background_val = group.get("background")
                background = str(background_val).strip() if background_val else None
                ai_review_goal_val = group.get("ai_review_goal")
                ai_review_goal = str(ai_review_goal_val).strip() if ai_review_goal_val else None
                ubv_val = group.get("user_business_version")
                user_business_version = str(ubv_val).strip() if ubv_val else None

                # Create WorkOrder
                wo = WorkOrder(
                    id=uuid4(),
                    project_id=project_id,
                    family_id=uuid4(),
                    workflow_version=1,
                    name=name,
                    original_requirement=original_requirement,
                    background=background,
                    ai_review_goal=ai_review_goal,
                    user_business_version=user_business_version,
                )
                created_wo = uow.work_orders.create(wo)

                # Create snapshots
                for story, version, source_refs in group_stories:
                    snapshot = _build_snapshot(
                        work_order_id=created_wo.id,
                        request_id=request_id,
                        request_payload_fingerprint=request_payload_fp,
                        story=story,
                        version=version,
                        source_refs=source_refs,
                    )
                    uow.work_order_story_snapshots.create(snapshot)

                created_results.append(
                    {
                        "group_key": group_key,
                        "work_order_id": str(created_wo.id),
                        "name": name,
                        "status": "draft",
                        "story_ids": [str(s[0].id) for s in group_stories],
                        "story_titles": [v.title for _, v, _ in group_stories],
                        "story_numbers": [s.story_number for s, _, _ in group_stories],
                    }
                )

            uow.commit()

        snapshot_count = len(all_request_story_ids)
        return {
            "request_id": str(request_id),
            "created_work_orders": created_results,
            "snapshot_count": snapshot_count,
            "is_replay": False,
        }

    # ── Internal helpers ──

    def _validate_groups_exactly_once(
        self,
        all_request_story_ids: list[UUID],
        groups: list[dict[str, object]],
    ) -> None:
        """校验每个 Story 在请求中恰好出现一次。"""
        seen: set[UUID] = set()
        for sid in all_request_story_ids:
            if sid in seen:
                raise WorkOrderGroupingDuplicateStoryError(f"Story {sid} 在请求中重复出现")
            seen.add(sid)

        # Check no empty groups
        for idx, group in enumerate(groups):
            raw_ids = group.get("story_ids")
            if not raw_ids or not isinstance(raw_ids, list) or len(raw_ids) == 0:
                raise WorkOrderGroupingEmptyGroupError(
                    f"Group {group.get('group_key', idx)} 没有 Story"
                )

    def _lock_and_validate_stories(
        self,
        uow: SqlAlchemyUnitOfWork,
        session_id: UUID,
        project_id: UUID,
        story_ids: list[UUID],
    ) -> list[UserStory]:
        """SELECT FOR UPDATE 锁定 Story 行，按 story_id 升序。"""
        from reqpilot.infrastructure.database.models.user_story import (
            UserStoryRecord,
        )

        session = uow._session
        assert session is not None, "UoW session not initialized"

        sorted_ids = sorted(story_ids)
        stmt = (
            session.query(UserStoryRecord)
            .filter(UserStoryRecord.id.in_(sorted_ids))
            .order_by(UserStoryRecord.id.asc())
            .with_for_update()
        )
        records = stmt.all()
        records.sort(key=lambda r: r.id)

        if len(records) != len(sorted_ids):
            found = {r.id for r in records}
            missing = [sid for sid in sorted_ids if sid not in found]
            raise WorkOrderGroupingStoryNotFoundError(f"Story 不存在: {missing}")

        from reqpilot.domain.enums import StoryStatus as SS

        stories: list[UserStory] = []
        for record in records:
            if record.session_id != session_id:
                raise WorkOrderGroupingSessionMismatchError(f"Story {record.id} session 不匹配")
            story = UserStory(
                id=record.id,
                session_id=record.session_id,
                project_id=record.project_id,
                origin_batch_id=record.origin_batch_id,
                story_number=record.story_number,
                status=SS(record.status),
                adopted_version_id=record.adopted_version_id,
                row_version=record.row_version,
                contains_assumptions=record.contains_assumptions,
                created_at=record.created_at,
                updated_at=record.updated_at,
                discarded_at=record.discarded_at,
                created_by=record.created_by,
            )
            stories.append(story)

        return stories

    def _validate_locked_stories(
        self,
        stories: list[UserStory],
        expected_fingerprint: str,
    ) -> None:
        """锁后重新验证 eligibility 和 fingerprint。"""
        for story in stories:
            self._check_eligibility(story)

        actual = _compute_source_fingerprint(stories, "one_story_per_work_order")
        if actual != expected_fingerprint:
            raise WorkOrderGroupingStaleError("Story 数据在 Preview 后发生变化，请重新生成 Preview")


# ── Helpers ──


def _build_original_requirement(version: UserStoryVersion) -> str:
    """从 adopted version 构建 WorkOrder.original_requirement 文本。"""
    lines: list[str] = []
    lines.append("## 用户故事")
    lines.append("")
    lines.append(f"As a {version.user_role}")
    lines.append(f"I want {version.goal}")
    lines.append(f"So that {version.business_value}")

    if version.description:
        lines.append("")
        lines.append("## 描述")
        lines.append("")
        lines.append(version.description)

    if version.acceptance_criteria:
        lines.append("")
        lines.append("## 验收标准")
        lines.append("")
        for ac in version.acceptance_criteria:
            lines.append(f"- {ac}")

    if version.business_rules:
        lines.append("")
        lines.append("## 业务规则")
        lines.append("")
        for br in version.business_rules:
            lines.append(f"- {br}")

    if version.assumptions:
        lines.append("")
        lines.append("## 假设")
        lines.append("")
        for a in version.assumptions:
            lines.append(f"- {a}")

    return "\n".join(lines)


def _compute_source_fingerprint(
    stories: list[UserStory],
    strategy: str,
) -> str:
    """计算 source_fingerprint——基于 Story IDs + adopted_version_ids + row_versions。"""
    parts: dict[str, object] = {
        "story_ids": sorted(str(s.id) for s in stories),
        "adopted_version_ids": sorted(
            str(s.adopted_version_id) for s in stories if s.adopted_version_id is not None
        ),
        "row_versions": sorted(str(s.row_version) for s in stories),
        "strategy": strategy,
    }
    canonical = dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def _compute_request_fingerprint(
    story_ids: list[UUID],
    groups: list[dict[str, object]],
) -> str:
    """计算请求 payload 指纹——用于请求级幂等。"""
    group_fps: list[dict[str, object]] = []
    for g in groups:
        group_fps.append(
            {
                "group_key": str(g.get("group_key", "")),
                "name": str(g.get("name", "")),
                "original_requirement": str(g.get("original_requirement", "")),
                "story_ids": sorted(
                    str(s) for raw in [g.get("story_ids", [])] if isinstance(raw, list) for s in raw
                ),
            }
        )
    parts: dict[str, object] = {
        "story_ids": sorted(str(s) for s in story_ids),
        "groups": group_fps,
    }
    canonical = dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def _build_replay_result(
    snapshots: list[WorkOrderStorySnapshot],
    request_id: UUID,
) -> dict[str, object]:
    """从已有 snapshot 重构 replay 结果。"""
    wo_map: dict[UUID, list[UUID]] = {}
    for snap in snapshots:
        wo_map.setdefault(snap.work_order_id, []).append(snap.story_id)

    created: list[dict[str, object]] = []
    idx = 0
    for wo_id, story_ids in wo_map.items():
        idx += 1
        created.append(
            {
                "group_key": f"group-{idx:03d}",
                "work_order_id": str(wo_id),
                "story_ids": [str(s) for s in story_ids],
            }
        )

    return {
        "request_id": str(request_id),
        "created_work_orders": created,
        "snapshot_count": len(snapshots),
        "is_replay": True,
    }


def _build_snapshot(
    work_order_id: UUID,
    request_id: UUID,
    request_payload_fingerprint: str,
    story: UserStory,
    version: UserStoryVersion,
    source_refs: list[UserStorySourceRef],
) -> WorkOrderStorySnapshot:
    """从 Story + Version + SourceRefs 构建不可变快照。"""
    from datetime import UTC, datetime

    payload = StorySnapshotPayload(
        title=version.title,
        user_role=version.user_role,
        goal=version.goal,
        business_value=version.business_value,
        description=version.description,
        acceptance_criteria=list(version.acceptance_criteria),
        business_rules=list(version.business_rules),
        assumptions=list(version.assumptions),
        dependencies=list(version.dependencies),
        risks=list(version.risks),
        priority=version.priority,
        contains_assumptions=story.contains_assumptions,
        story_status=story.status.value,
        version_number=version.version_number,
        change_source=version.change_source.value,
    )

    ref_items: list[SourceRefSnapshotItem] = []
    for ref in source_refs:
        ref_items.append(
            SourceRefSnapshotItem(
                field_name=str(getattr(ref, "field_name", "")),
                source_type=str(getattr(ref, "source_type", "")),
                source_id=getattr(ref, "source_id", uuid4()),
                source_version_id=getattr(ref, "source_version_id", None),
                display_label=str(getattr(ref, "display_label", "")),
                locator=getattr(ref, "locator", None),
                is_inference=bool(getattr(ref, "is_inference", False)),
                was_unavailable=bool(getattr(ref, "unavailable_snapshot", None) is not None),
            )
        )

    refs_snapshot = SourceRefsSnapshot(
        items=ref_items,
        snapshot_generated_at=datetime.now(UTC),
    )

    return WorkOrderStorySnapshot(
        work_order_id=work_order_id,
        story_id=story.id,
        story_version_id=version.id,
        story_number=story.story_number,
        snapshot_payload=payload,
        source_refs_snapshot=refs_snapshot,
        request_id=request_id,
        request_payload_fingerprint=request_payload_fingerprint,
    )
