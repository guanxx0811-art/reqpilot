"""WorkOrderAIService——Phase 10A-2 核心完整流程编排。

职责：
- 保存文档准备阶段（字段 + 文档版本关联）
- 提交并启动 AI 评审（创建 ReviewRun + ReviewRunSource + WorkflowExecution + fake 执行）
- 列出工作单的 AI 评审历史
- 编辑 AI 结果
- 选择当前有效 ReviewRun
- 提交人工审核
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from datetime import timedelta as td
from typing import cast
from uuid import UUID, uuid4

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.document_versions.repository import DocumentVersionRepository
from reqpilot.domain.enums import (
    RequirementType,
    ReviewRunStatus,
    RiskLevel,
    WorkOrderPhase,
    WorkOrderStatus,
)
from reqpilot.domain.errors import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)
from reqpilot.domain.work_orders.entity import WorkOrder

# ── Fake AI 结果生成 ──


def _generate_fake_requirements(
    wo_original_requirement: str,
    wo_background: str | None,
    wo_ai_review_goal: str | None,
    wo_user_business_version: str | None,
) -> list[dict[str, object]]:
    """根据工作单输入生成确定性 fake AI 结果。

    3 类候选：
    A. 核心需求候选——标题和描述直接来源于 original_requirement
    B. 验收标准建议——针对原始需求生成模板化验收条件
    C. 待澄清项——根据缺失信息生成澄清问题
    """
    req_text = wo_original_requirement.strip()
    bg_text = (wo_background or "").strip()
    goal_text = (wo_ai_review_goal or "").strip()

    # 从原始需求中提取关键词用于生成标题
    # 取前 80 个字作为需求摘要
    summary = req_text[:80] + ("…" if len(req_text) > 80 else "")

    results: list[dict[str, object]] = []

    # ── A. 核心需求候选（2-3 条，直接来源于原始需求）──
    core_title = _extract_core_title(req_text)
    results.append(
        {
            "title": core_title,
            "description": summary,
            "requirement_type": RequirementType.FUNCTIONAL,
            "user_role": "产品经理",
            "scenario": f"用户基于以下原始需求发起评审：{summary}",
            "expected_behavior": f"系统应满足原始需求中描述的核心功能：{summary}",
            "business_rules": (
                "需求中明确的业务约束需逐一验证",
                "涉及数据变更的操作需记录日志",
            ),
            "acceptance_criteria": (
                f"功能满足「{core_title}」描述的核心场景",
                "关键路径可通过手工测试验证",
                "异常输入有明确的错误提示",
            ),
            "risk_level": RiskLevel.MEDIUM,
            "confidence": 0.85,
        }
    )

    # 如果背景描述充分，生成第二条核心候选
    if bg_text and len(bg_text) > 20:
        bg_summary = bg_text[:60] + ("…" if len(bg_text) > 60 else "")
        results.append(
            {
                "title": f"业务背景相关需求：{bg_summary}",
                "description": f"基于需求背景：{bg_summary}",
                "requirement_type": RequirementType.BUSINESS_RULE,
                "user_role": "业务方",
                "scenario": f"根据需求背景「{bg_summary}」推导的业务场景",
                "expected_behavior": "业务规则应在所有相关功能中一致执行",
                "business_rules": (
                    "业务规则需与现有系统逻辑兼容",
                    "边界情况需明确处理策略",
                ),
                "acceptance_criteria": (
                    "业务规则可通过测试用例验证",
                    "与现有系统不产生冲突",
                ),
                "risk_level": RiskLevel.MEDIUM,
                "confidence": 0.78,
            }
        )

    # ── B. 验收标准建议（1-2 条）──
    results.append(
        {
            "title": f"验收标准建议：{core_title}",
            "description": f"针对「{core_title}」的可验证验收条件建议",
            "requirement_type": RequirementType.FUNCTIONAL,
            "user_role": "测试工程师",
            "scenario": "QA 根据 AI 生成的验收标准建议验证需求实现",
            "expected_behavior": "所有验收标准均可通过自动化或手工测试验证",
            "business_rules": (),
            "acceptance_criteria": (
                "正向场景：输入合法数据，功能正常执行",
                "边界场景：输入边界值，系统行为符合预期",
                "异常场景：输入非法数据，系统给出明确错误提示",
                "如有性能要求，需在验收标准中明确指标",
            ),
            "risk_level": RiskLevel.LOW,
            "confidence": 0.80,
        }
    )

    # 如果有 AI 评审目标，生成针对性验收建议
    if goal_text:
        goal_summary = goal_text[:60] + ("…" if len(goal_text) > 60 else "")
        results.append(
            {
                "title": f"评审重点验收：{goal_summary}",
                "description": f"基于 AI 评审目标「{goal_summary}」的专项验收建议",
                "requirement_type": RequirementType.NON_FUNCTIONAL,
                "user_role": "技术负责人",
                "scenario": f"针对评审目标「{goal_summary}」进行专项检查",
                "expected_behavior": "评审目标中列出的关注点需逐一验证",
                "business_rules": (),
                "acceptance_criteria": (
                    f"满足「{goal_summary}」中提出的评审关注点",
                    "相关风险已有应对策略或接受决策",
                ),
                "risk_level": RiskLevel.MEDIUM,
                "confidence": 0.72,
            }
        )

    # ── C. 待澄清项（1-2 条）──
    clarification_items: list[str] = []
    if "用户" not in req_text and "角色" not in req_text:
        clarification_items.append("原始需求未明确用户角色和使用者范围")
    if "权限" not in req_text and "访问" not in req_text:
        clarification_items.append("未说明权限控制要求")
    if "异常" not in req_text and "错误" not in req_text and "失败" not in req_text:
        clarification_items.append("未描述异常情况和错误处理策略")
    if "数据" not in req_text and "存储" not in req_text:
        clarification_items.append("未明确数据来源、数据格式或存储要求")

    # 如果确实没有需要澄清的项，生成通用澄清
    if not clarification_items:
        clarification_items.append("需求描述较完整，建议确认非功能性需求（性能、安全、可用性）")

    for item in clarification_items[:2]:
        results.append(
            {
                "title": f"待澄清：{item}",
                "description": f"AI 评审发现以下信息缺失：{item}。建议与需求方确认后补充。",
                "requirement_type": RequirementType.FUNCTIONAL,
                "user_role": "待确认",
                "scenario": "待需求方补充信息后明确",
                "expected_behavior": "待澄清——需确认后方可定义预期行为",
                "business_rules": (),
                "acceptance_criteria": (
                    f"已与需求方确认「{item}」",
                    "确认结果已记录到工作单",
                ),
                "risk_level": RiskLevel.HIGH,
                "confidence": 0.45,
            }
        )

    return results


def _extract_core_title(req_text: str) -> str:
    """从原始需求中提取核心标题。"""
    # 取第一行或前 40 字作为标题基础
    first_line = req_text.split("\n")[0].strip()
    if len(first_line) > 40:
        first_line = first_line[:40] + "…"
    if first_line:
        return f"核心需求：{first_line}"
    return "核心需求（原始输入）"


def _generate_fake_evidence_text(
    index: int,
    req_title: str,
    source_names: list[str],
) -> str:
    """生成真实的 fake evidence 文本。

    如果有文档：使用文档名称和版本。
    如果无文档：引用工作单原始需求。
    """
    if source_names:
        doc_ref = source_names[index % len(source_names)]
        return f"来源文档：{doc_ref}，暂无定位片段"
    return "来源：工作单原始需求"


# ── DTO ──


@dataclass
class SaveDocumentPreparationInput:
    project_id: UUID
    work_order_id: UUID
    name: str | None = None
    original_requirement: str | None = None
    user_business_version: str | None = None
    background: str | None = None
    ai_review_goal: str | None = None
    document_version_entries: list[tuple[UUID, UUID]] | None = None
    # 10A-4: concurrency
    expected_row_version: int | None = None
    lock_token: str | None = None
    request_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AIReviewInfo:
    review_run_id: UUID
    status: str
    workflow_execution_id: UUID | None
    workflow_status: str | None
    review_goal: str | None
    created_at: str
    completed_at: str | None
    is_current: bool
    requirements_count: int


@dataclass(frozen=True, slots=True)
class AIReviewDetail:
    review_run_id: UUID
    status: str
    workflow_execution_id: UUID | None
    workflow_status: str | None
    review_goal: str | None
    created_at: str
    completed_at: str | None
    source_document_versions: list[dict[str, object]]
    requirements: list[dict[str, object]]


@dataclass(frozen=True, slots=True)
class StartAIReviewResult:
    review_run_id: UUID
    workflow_execution_id: UUID
    review_run_status: str
    workflow_status: str
    requirements_count: int


# ── Service ──


class WorkOrderAIService:
    """Phase 10A-2 核心编排服务。

    不依赖 LangGraph、模型网关或 Qdrant。
    使用 fake 数据直接写入数据库。
    """

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        version_repo: DocumentVersionRepository,
    ) -> None:
        self._uow_factory = uow_factory
        self._version_repo = version_repo

    # ── 文档准备阶段 ──

    def save_document_preparation(self, input: SaveDocumentPreparationInput) -> WorkOrder:
        """保存文档准备阶段输入。不推进阶段，不创建 ReviewRun。

        10A-4: row_version optimistic concurrency + request_id idempotency.
        """
        import hashlib
        import json
        from uuid import uuid4 as _uuid4

        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(input.project_id, input.work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {input.work_order_id} 不存在")

            if wo.phase is not WorkOrderPhase.DOCUMENT_PREPARATION:
                raise ConflictError("当前阶段不是文档准备，无法保存")

            # ── 10A-4: request_id idempotency ──
            if input.request_id is not None:
                raw = json.dumps(
                    {
                        "name": input.name,
                        "original_requirement": input.original_requirement,
                        "user_business_version": input.user_business_version,
                        "background": input.background,
                        "ai_review_goal": input.ai_review_goal,
                        "document_version_entries": (
                            [(str(a), str(b)) for a, b in sorted(input.document_version_entries)]
                            if input.document_version_entries
                            else None
                        ),
                    },
                    sort_keys=True,
                )
                fp = hashlib.sha256(raw.encode()).hexdigest()

                from reqpilot.infrastructure.database.models.work_order_save_request import (
                    WorkOrderSaveRequestRecord,
                )

                existing_req = uow._session.execute(  # type: ignore[attr-defined]
                    __import__("sqlalchemy")
                    .select(WorkOrderSaveRequestRecord)
                    .where(
                        WorkOrderSaveRequestRecord.project_id == input.project_id,
                        WorkOrderSaveRequestRecord.work_order_id == input.work_order_id,
                        WorkOrderSaveRequestRecord.request_id == input.request_id,
                    )
                ).scalar_one_or_none()
                if existing_req:
                    if existing_req.payload_fingerprint != fp:
                        raise ConflictError("request_id 已存在但 payload 不同")
                    return wo

            # ── 10A-4: concurrency verification ──
            _verify_concurrency(
                uow, wo, input.expected_row_version, input.lock_token, input.work_order_id
            )

            # 更新字段
            if input.name is not None:
                object.__setattr__(wo, "name", input.name.strip())
            if input.original_requirement is not None:
                object.__setattr__(wo, "original_requirement", input.original_requirement.strip())
            if input.user_business_version is not None:
                ubv = input.user_business_version.strip()
                object.__setattr__(wo, "user_business_version", ubv or None)
            if input.background is not None:
                bg = input.background.strip()
                object.__setattr__(wo, "background", bg or None)
            if input.ai_review_goal is not None:
                goal = input.ai_review_goal.strip()
                object.__setattr__(wo, "ai_review_goal", goal or None)

            saved = uow.work_orders.update(wo)

            # ── 10A-4: record save request (use same fp as check above) ──
            if input.request_id is not None:
                from reqpilot.infrastructure.database.models.work_order_save_request import (
                    WorkOrderSaveRequestRecord,
                )

                uow._session.add(  # type: ignore[attr-defined]
                    WorkOrderSaveRequestRecord(
                        id=_uuid4(),
                        project_id=input.project_id,
                        work_order_id=input.work_order_id,
                        request_id=input.request_id,
                        payload_fingerprint=fp,
                        saved_row_version=saved.row_version,
                    )
                )

            # 更新文档版本关联（全量替换）
            if input.document_version_entries is not None:
                uow.work_orders.replace_document_versions(
                    input.project_id,
                    input.work_order_id,
                    input.document_version_entries,
                )

            uow.commit()
            return saved

    def get_document_versions(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[dict[str, object]]:
        """获取工作单关联的文档版本列表。"""
        uow = self._uow_factory()
        with uow:
            entries = uow.work_orders.get_document_version_ids(project_id, work_order_id)
            result: list[dict[str, object]] = []
            for doc_id, dv_id in entries:
                info: dict[str, object] = {
                    "document_id": str(doc_id),
                    "document_version_id": str(dv_id),
                }
                # Try to look up document version for metadata
                try:
                    version = self._version_repo.get_by_id(project_id, doc_id, dv_id)
                    if version:
                        info["filename"] = version.filename
                        info["document_type"] = version.document_type.value
                        info["version_number"] = version.version_number
                except Exception:
                    pass
                result.append(info)
            uow.commit()
            return result

    # ── 提交并开始 AI 评审（入队）──

    def start_ai_review(self, project_id: UUID, work_order_id: UUID) -> StartAIReviewResult:
        """创建 ReviewRun + ReviewRunSource + WorkflowExecution，入队等待 worker 执行。

        API 只负责入队。实际执行由 worker 异步完成。
        """
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            # 1. 校验阶段
            if wo.phase not in (
                WorkOrderPhase.DOCUMENT_PREPARATION,
                WorkOrderPhase.AI_REVIEW,
            ):
                raise ConflictError(f"当前阶段为 {wo.phase.value}，无法提交 AI 评审")

            # 2. 校验没有运行中的 ReviewRun
            existing_reviews = uow.review_runs.list_by_work_order(project_id, work_order_id)
            for rev in existing_reviews:
                if rev.status in (ReviewRunStatus.PENDING, ReviewRunStatus.RUNNING):
                    raise ConflictError("已有正在运行的 AI 评审，请等待完成后再提交")

            # 3. 获取关联的文档版本
            doc_entries = uow.work_orders.get_document_version_ids(project_id, work_order_id)

            # 4. 创建 ReviewRun（PENDING）
            review_run_id = uuid4()
            review_run = ReviewRun.for_create(
                project_id=project_id,
                review_goal=wo.ai_review_goal,
                work_order_id=work_order_id,
            )
            object.__setattr__(review_run, "id", review_run_id)

            # 5. 创建 ReviewRunSource
            sources: list[ReviewRunSource] = []
            for i, (doc_id, dv_id) in enumerate(doc_entries):
                sources.append(
                    ReviewRunSource(
                        project_id=project_id,
                        review_run_id=review_run_id,
                        document_id=doc_id,
                        document_version_id=dv_id,
                        ordinal=i,
                    )
                )

            uow.review_runs.create(review_run, sources)

            # 6. 创建 WorkflowExecution（QUEUED）
            we_id = uuid4()
            we = ReviewWorkflowExecution(
                project_id=project_id,
                review_run_id=review_run_id,
                request_id=uuid4(),
                id=we_id,
                status=WorkflowExecutionStatus.QUEUED,
            )
            uow.workflow_executions.enqueue(we)

            # 7. 推进工作单阶段和状态
            if wo.phase is WorkOrderPhase.DOCUMENT_PREPARATION:
                object.__setattr__(wo, "phase", WorkOrderPhase.AI_REVIEW)
            object.__setattr__(wo, "status", WorkOrderStatus.AI_REVIEW_QUEUED)
            object.__setattr__(wo, "current_review_run_id", review_run_id)
            uow.work_orders.update(wo)

            uow.commit()

        return StartAIReviewResult(
            review_run_id=review_run_id,
            workflow_execution_id=we_id,
            review_run_status=ReviewRunStatus.PENDING.value,
            workflow_status=WorkflowExecutionStatus.QUEUED.value,
            requirements_count=0,
        )

    # ── Worker 执行入口 ──

    def execute_pending_work_order_review(self) -> StartAIReviewResult | None:
        """Worker 入口：从 queue 中 claim 一个 QUEUED 的 work order review 并执行。

        使用现有 durable queue 的 claim 机制（SELECT FOR UPDATE SKIP LOCKED）。
        返回 None 表示当前无待执行任务。
        """
        uow = self._uow_factory()
        with uow:
            # 从现有 queue 中选择一个 QUEUED execution
            execution = uow.workflow_executions.select_next_queued_for_update()
            if execution is None:
                uow.commit()
                return None

            pid = execution.project_id
            rid = execution.review_run_id
            wid = execution.id

            # 验证 ReviewRun 属于 work order
            review_run = uow.review_runs.get_by_id(pid, rid)
            if review_run is None or review_run.work_order_id is None:
                uow.commit()
                return None

            wo_id = review_run.work_order_id

            # 10A-4: Cancellation checkpoint 1 — check before claim
            wo = uow.work_orders.get_by_id(pid, wo_id)
            if wo is not None and wo.status is WorkOrderStatus.CANCELLING:
                uow.workflow_executions.mark_cancelled(pid, wid)
                object.__setattr__(wo, "status", WorkOrderStatus.CANCELLED)
                uow.work_orders.update(wo)
                uow.commit()
                return None

            # Claim ReviewRun PENDING → RUNNING
            token = uuid4()
            stale_before = datetime.now(UTC) - td(minutes=5)
            uow.review_runs.claim_for_execution(pid, rid, token, stale_before)

            # Claim WorkflowExecution QUEUED → RUNNING
            uow.workflow_executions.claim_queued(
                project_id=pid,
                execution_id=wid,
                processing_token=token,
                worker_id="fake-wo-worker",
                started_at=datetime.now(UTC),
            )

            # 10A-4: Cancellation checkpoint 2 — before writing candidates
            wo = uow.work_orders.get_by_id(pid, wo_id)
            if wo is not None and wo.status is WorkOrderStatus.CANCELLING:
                uow.workflow_executions.mark_cancelled(pid, wid)
                uow.review_runs.mark_cancelled(pid, rid)
                object.__setattr__(wo, "status", WorkOrderStatus.CANCELLED)
                uow.work_orders.update(wo)
                uow.commit()
                return None

            # 写入 fake 需求（基于工作单输入）
            req_count = self._write_fake_requirements(uow, pid, rid, wo)

            # Complete ReviewRun RUNNING → COMPLETED
            uow.review_runs.complete(pid, rid, token)

            # Complete WorkflowExecution RUNNING → COMPLETED
            uow.workflow_executions.complete_running(
                project_id=pid,
                execution_id=wid,
                processing_token=token,
                completed_at=datetime.now(UTC),
            )

            # 更新 WorkOrder 状态
            if wo is not None:
                object.__setattr__(wo, "status", WorkOrderStatus.AI_REVIEW_PENDING_CONFIRMATION)
                uow.work_orders.update(wo)

            uow.commit()

        return StartAIReviewResult(
            review_run_id=rid,
            workflow_execution_id=wid,
            review_run_status=ReviewRunStatus.COMPLETED.value,
            workflow_status=WorkflowExecutionStatus.COMPLETED.value,
            requirements_count=req_count,
        )

    # ── AI 评审列表 ──

    def list_ai_reviews(self, project_id: UUID, work_order_id: UUID) -> list[AIReviewInfo]:
        """列出工作单的所有 ReviewRun。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            reviews = uow.review_runs.list_by_work_order(project_id, work_order_id)
            current_id = wo.current_review_run_id
            result: list[AIReviewInfo] = []
            for rev in reviews:
                we = uow.workflow_executions.get_active_for_review_run(project_id, rev.id)
                # 查询需求数量
                req_count = 0
                try:
                    reqs = uow.requirements.list_by_project(project_id, limit=100)
                    req_count = sum(1 for r in reqs if r.created_by_review_run_id == rev.id)
                except Exception:
                    pass

                result.append(
                    AIReviewInfo(
                        review_run_id=rev.id,
                        status=rev.status.value,
                        workflow_execution_id=we.id if we else None,
                        workflow_status=we.status.value if we else None,
                        review_goal=rev.review_goal,
                        created_at=rev.created_at.isoformat() if rev.created_at else "",
                        completed_at=rev.completed_at.isoformat() if rev.completed_at else None,
                        is_current=rev.id == current_id,
                        requirements_count=req_count,
                    )
                )
            uow.commit()
            return result

    # ── AI 评审详情 ──

    def get_ai_review_detail(
        self, project_id: UUID, work_order_id: UUID, review_run_id: UUID
    ) -> AIReviewDetail:
        """获取单个 ReviewRun 的详情，包含文档快照和需求。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            rev = uow.review_runs.get_by_id(project_id, review_run_id)
            if rev is None:
                raise NotFoundError(f"ReviewRun {review_run_id} 不存在")

            # 文档快照
            sources = uow.review_runs.list_sources(project_id, review_run_id)
            doc_versions: list[dict[str, object]] = []
            for src in sources:
                version = self._version_repo.get_by_id(
                    project_id, src.document_id, src.document_version_id
                )
                doc_versions.append(
                    {
                        "document_id": str(src.document_id),
                        "document_version_id": str(src.document_version_id),
                        "ordinal": src.ordinal,
                        "filename": version.filename if version else None,
                    }
                )

            # 需求
            reqs = uow.requirements.list_by_project(project_id, limit=500)
            requirements: list[dict[str, object]] = []
            for r in reqs:
                if r.created_by_review_run_id != review_run_id:
                    continue
                if not _is_review_candidate(r.origin_key):
                    continue
                current_v = uow.requirements.get_current_version(project_id, r.id)
                # 获取 Evidence
                evidence_info: list[dict[str, object]] = []
                has_sources = len(uow.review_runs.list_sources(project_id, review_run_id)) > 0
                if current_v and has_sources:
                    try:
                        ev_links = uow.evidence.list_for_requirement_version(
                            project_id, current_v.id
                        )
                        for ev, relation in ev_links:
                            evidence_info.append(
                                {
                                    "evidence_id": str(ev.id),
                                    "document_id": str(ev.document_id),
                                    "document_version_id": str(ev.document_version_id),
                                    "text_snippet": ev.text_snapshot,
                                    "reference": ev.reference_snapshot,
                                    "relation": relation.value,
                                }
                            )
                    except Exception:
                        pass

                requirements.append(
                    {
                        "requirement_id": str(r.id),
                        "origin_key": r.origin_key,
                        "title": current_v.title if current_v else "",
                        "description": current_v.description if current_v else None,
                        "requirement_type": (current_v.requirement_type.value if current_v else ""),
                        "user_role": current_v.user_role if current_v else None,
                        "scenario": current_v.scenario if current_v else None,
                        "expected_behavior": (current_v.expected_behavior if current_v else None),
                        "business_rules": (list(current_v.business_rules) if current_v else []),
                        "acceptance_criteria": (
                            list(current_v.acceptance_criteria) if current_v else []
                        ),
                        "risk_level": (current_v.risk_level.value if current_v else ""),
                        "confidence": current_v.confidence if current_v else None,
                        "status": r.status.value,
                        "evidence": evidence_info,
                    }
                )

            we = uow.workflow_executions.get_active_for_review_run(project_id, review_run_id)
            uow.commit()

            return AIReviewDetail(
                review_run_id=rev.id,
                status=rev.status.value,
                workflow_execution_id=we.id if we else None,
                workflow_status=we.status.value if we else None,
                review_goal=rev.review_goal,
                created_at=rev.created_at.isoformat() if rev.created_at else "",
                completed_at=rev.completed_at.isoformat() if rev.completed_at else None,
                source_document_versions=doc_versions,
                requirements=requirements,
            )

    # ── 编辑 AI 结果 ──

    def update_ai_results(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        requirements: list[dict[str, object]],
        expected_row_version: int | None = None,
        lock_token: str | None = None,
    ) -> None:
        """保存人工编辑后的 AI 结果。10A-4: row_version + lock_token concurrency."""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            # 10A-4: concurrency verification
            _verify_concurrency(uow, wo, expected_row_version, lock_token, work_order_id)

            rev = uow.review_runs.get_by_id(project_id, review_run_id)
            if rev is None:
                raise NotFoundError(f"ReviewRun {review_run_id} 不存在")

            for req_data in requirements:
                req_id = UUID(str(req_data["requirement_id"]))
                current_v = uow.requirements.get_current_version(project_id, req_id)
                if current_v is None:
                    continue

                # 构建更新后的 RequirementVersion
                updated_version = RequirementVersion(
                    project_id=project_id,
                    requirement_id=req_id,
                    version_number=current_v.version_number + 1,
                    title=str(req_data.get("title", current_v.title)),
                    requirement_type=RequirementType(
                        cast(
                            str, req_data.get("requirement_type", current_v.requirement_type.value)
                        )
                    ),
                    id=uuid4(),
                    review_run_id=review_run_id,
                    description=str(req_data.get("description", ""))
                    if req_data.get("description")
                    else current_v.description,
                    user_role=str(req_data.get("user_role", ""))
                    if req_data.get("user_role")
                    else current_v.user_role,
                    scenario=str(req_data.get("scenario", ""))
                    if req_data.get("scenario")
                    else current_v.scenario,
                    expected_behavior=str(req_data.get("expected_behavior", ""))
                    if req_data.get("expected_behavior")
                    else current_v.expected_behavior,
                    business_rules=tuple(
                        cast(list[str], req_data.get("business_rules", []))
                        or list(current_v.business_rules)
                    ),
                    acceptance_criteria=tuple(
                        cast(list[str], req_data.get("acceptance_criteria", []))
                        or list(current_v.acceptance_criteria)
                    ),
                    risk_level=RiskLevel(
                        cast(str, req_data.get("risk_level", current_v.risk_level.value))
                    ),
                    confidence=float(cast(float, req_data["confidence"]))
                    if req_data.get("confidence") is not None
                    else current_v.confidence,
                )
                new_version = uow.requirements.append_version(updated_version)

                # 复制旧版本的 Evidence 链接到新版本
                try:
                    existing_links = uow.evidence.list_for_requirement_version(
                        project_id, current_v.id
                    )
                    if existing_links:
                        new_links = [
                            __import__(
                                "reqpilot.domain.evidence.entity",
                                fromlist=["RequirementVersionEvidence"],
                            ).RequirementVersionEvidence(
                                project_id=project_id,
                                requirement_version_id=new_version.id,
                                evidence_id=ev.id,
                                relation=relation,
                            )
                            for ev, relation in existing_links
                        ]
                        uow.evidence.link_to_requirement_version(
                            project_id, new_version.id, new_links
                        )
                except Exception:
                    pass  # evidence copy 失败不阻塞编辑

            uow.commit()

    # ── 选择当前有效 ReviewRun ──

    def select_review_run(
        self, project_id: UUID, work_order_id: UUID, review_run_id: UUID
    ) -> WorkOrder:
        """选择当前有效 ReviewRun。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            rev = uow.review_runs.get_by_id(project_id, review_run_id)
            if rev is None:
                raise NotFoundError(f"ReviewRun {review_run_id} 不存在")
            if rev.work_order_id != work_order_id:
                raise ValidationError("ReviewRun 不属于此工作单")

            if rev.status is not ReviewRunStatus.COMPLETED:
                raise ConflictError("只能选择已完成的 ReviewRun")

            object.__setattr__(wo, "current_review_run_id", review_run_id)
            saved = uow.work_orders.update(wo)
            uow.commit()
            return saved

    # ── 提交人工审核 ──

    def submit_for_human_review(self, project_id: UUID, work_order_id: UUID) -> WorkOrder:
        """提交人工审核。

        校验：
        - 当前存在有效 ReviewRun
        - 当前 ReviewRun 已完成
        - AI 结果不为空
        - 没有运行中的 ReviewRun
        - 当前阶段为 AI_REVIEW
        """
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

            # 校验阶段
            if wo.phase is not WorkOrderPhase.AI_REVIEW:
                raise ConflictError(f"当前阶段为 {wo.phase.value}，无法提交人工审核")

            # 校验当前有效 ReviewRun
            current_run_id = wo.current_review_run_id
            if current_run_id is None:
                raise ValidationError("没有当前有效的 ReviewRun")

            rev = uow.review_runs.get_by_id(project_id, current_run_id)
            if rev is None:
                raise NotFoundError(f"ReviewRun {current_run_id} 不存在")

            if rev.status is not ReviewRunStatus.COMPLETED:
                raise ConflictError("当前 ReviewRun 尚未完成")

            # 校验没有运行中的 ReviewRun
            all_reviews = uow.review_runs.list_by_work_order(project_id, work_order_id)
            for r in all_reviews:
                if r.status in (ReviewRunStatus.PENDING, ReviewRunStatus.RUNNING):
                    raise ConflictError("有待完成的 AI 评审，无法提交人工审核")

            # 校验 AI 结果不为空
            reqs = uow.requirements.list_by_project(project_id, limit=500)
            ai_result_count = sum(1 for r in reqs if r.created_by_review_run_id == current_run_id)
            if ai_result_count == 0:
                raise ValidationError("AI 结果为空，无法提交人工审核")

            # 推进阶段和状态
            object.__setattr__(wo, "phase", WorkOrderPhase.HUMAN_REVIEW)
            object.__setattr__(wo, "status", WorkOrderStatus.AWAITING_HUMAN_REVIEW)
            saved = uow.work_orders.update(wo)
            uow.commit()
            return saved

    # ── 内部 fake 需求写入 ──

    def _write_fake_requirements(
        self,
        uow: UnitOfWork,
        project_id: UUID,
        review_run_id: UUID,
        wo: WorkOrder | None,
    ) -> int:
        """写入 fake 需求数据到数据库，含 Evidence。

        需求内容基于 work order 的实际输入生成（非固定模板）。
        如果有文档版本：创建 Evidence 并链接真实文档信息。
        如果无文档：不创建 Evidence，前端显示\"来源：工作单原始需求\"。
        """
        if wo is None:
            return 0

        # 基于工作单输入生成 fake 需求
        fake_data = _generate_fake_requirements(
            wo_original_requirement=wo.original_requirement,
            wo_background=wo.background,
            wo_ai_review_goal=wo.ai_review_goal,
            wo_user_business_version=wo.user_business_version,
        )

        # 获取关联的文档版本
        sources = uow.review_runs.list_sources(project_id, review_run_id)
        has_documents = len(sources) > 0

        # 构建文档名称列表（用于 evidence text）
        source_names: list[str] = []
        if has_documents:
            for src in sources:
                try:
                    version = self._version_repo.get_by_id(
                        project_id, src.document_id, src.document_version_id
                    )
                    if version:
                        source_names.append(
                            f"{version.filename or '未命名文档'} / v{version.version_number}"
                        )
                    else:
                        source_names.append(f"Doc {str(src.document_id)[:8]}... / v?")
                except Exception:
                    source_names.append(f"Doc {str(src.document_id)[:8]}... / v?")

        version_ids: list[UUID] = []

        for i, data in enumerate(fake_data):
            req_id = uuid4()
            origin_key = f"WO_FAKE_R{i + 1:03d}"
            requirement = Requirement(
                project_id=project_id,
                origin_key=origin_key,
                id=req_id,
                created_by_review_run_id=review_run_id,
            )
            version_id = uuid4()
            req_version = RequirementVersion(
                project_id=project_id,
                requirement_id=req_id,
                version_number=1,
                title=str(data["title"]),
                requirement_type=data["requirement_type"],  # type: ignore[arg-type]
                id=version_id,
                review_run_id=review_run_id,
                description=str(data["description"]),
                user_role=str(data.get("user_role")) if data.get("user_role") else None,
                scenario=str(data.get("scenario")) if data.get("scenario") else None,
                expected_behavior=(
                    str(data["expected_behavior"]) if data.get("expected_behavior") else None
                ),
                business_rules=tuple(data.get("business_rules", ())),  # type: ignore[arg-type]
                acceptance_criteria=tuple(data.get("acceptance_criteria", ())),  # type: ignore[arg-type]
                risk_level=data.get("risk_level", RiskLevel.MEDIUM),  # type: ignore[arg-type]
                confidence=float(data["confidence"])  # type: ignore[arg-type]
                if data.get("confidence") is not None
                else None,
            )
            uow.requirements.create_with_initial_version(requirement, req_version)
            version_ids.append(version_id)

        # 如果有文档，为每条需求创建 Evidence
        if has_documents and source_names:
            self._write_fake_evidence(
                uow, project_id, review_run_id, sources, version_ids, source_names, fake_data
            )

        return len(fake_data)

    @staticmethod
    def _write_fake_evidence(
        uow: UnitOfWork,
        project_id: UUID,
        review_run_id: UUID,
        sources: list[ReviewRunSource],
        version_ids: list[UUID],
        source_names: list[str],
        fake_data: list[dict[str, object]],
    ) -> None:
        """为每条 fake 需求创建 Evidence 并链接。

        Evidence 文本使用真实文档名称和版本，不伪造章节号或内容。
        """
        from reqpilot.domain.enums import EvidenceRelation
        from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence

        evidence_records: list[Evidence] = []
        for i in range(len(version_ids)):
            req_title = str(fake_data[i].get("title", ""))
            src = sources[i % len(sources)]
            ev_text = _generate_fake_evidence_text(i, req_title, source_names)
            ev = Evidence(
                project_id=project_id,
                review_run_id=review_run_id,
                document_id=src.document_id,
                document_version_id=src.document_version_id,
                chunk_id=uuid4(),
                chunk_index=i,
                text_snapshot=ev_text,
                reference_snapshot=source_names[i % len(source_names)],
                source_type="fake_work_order",
            )
            evidence_records.append(ev)

        created = uow.evidence.create_many(evidence_records)

        # 链接到 RequirementVersion
        for i in range(len(version_ids)):
            version_id = version_ids[i]
            link = RequirementVersionEvidence(
                project_id=project_id,
                requirement_version_id=version_id,
                evidence_id=created[i].id,
                relation=EvidenceRelation.SUPPORTS,
            )
            uow.evidence.link_to_requirement_version(project_id, version_id, [link])


# ── 10A-4 Concurrency Helper ──


def _verify_concurrency(
    uow: object,
    wo: WorkOrder,
    expected_row_version: int | None,
    lock_token: str | None,
    work_order_id: UUID,
) -> None:
    """验证 row_version 和 lock_token——写入操作共用。"""
    if expected_row_version is not None:
        if expected_row_version != wo.row_version:
            raise ConflictError(
                f"row_version 不匹配: expected={expected_row_version}, actual={wo.row_version}"
            )
    # Phase 10B1: long-lived edit lock is temporarily disabled.
    # Optimistic concurrency is enforced by row_version only.
    # if lock_token:
    #     active_lock = uow.work_order_edit_locks.get_active_by_work_order(
    #         work_order_id
    #     )  # type: ignore[attr-defined]
    #     if active_lock is None or str(active_lock.lock_token) != lock_token:
    #         raise ConflictError("lock_token 不匹配或锁已过期")


def _is_review_candidate(origin_key: str) -> bool:
    """Return True if the requirement is an AI review candidate.

    Registered formal requirements (origin_key starting with ``REG_``)
    are created by the registration process and share the same
    ``created_by_review_run_id`` as the original candidates, but they
    are not review candidates.
    """
    return not origin_key.startswith("REG_")
