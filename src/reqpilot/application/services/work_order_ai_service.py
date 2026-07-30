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

# ── Fake AI 结果 ──

_FAKE_REQUIREMENTS = [
    {
        "title": "用户登录功能",
        "description": "系统应提供用户名和密码登录方式，支持记住登录状态。",
        "requirement_type": RequirementType.FUNCTIONAL,
        "user_role": "普通用户",
        "scenario": "用户打开系统登录页面，输入用户名和密码后点击登录按钮。",
        "expected_behavior": "系统验证凭据后跳转至主页；验证失败时显示明确错误提示。",
        "business_rules": ("密码长度不少于 8 位", "连续 5 次登录失败后锁定账号 15 分钟"),
        "acceptance_criteria": ("输入正确凭据可成功登录", "输入错误密码显示'用户名或密码错误'"),
        "risk_level": RiskLevel.LOW,
        "confidence": 0.95,
    },
    {
        "title": "数据导出功能",
        "description": "支持将查询结果导出为 Excel 或 CSV 格式。",
        "requirement_type": RequirementType.FUNCTIONAL,
        "user_role": "数据分析师",
        "scenario": "用户在数据列表页面选择导出格式后点击导出按钮。",
        "expected_behavior": "系统生成对应格式文件并触发下载；大数据量时显示进度提示。",
        "business_rules": ("单次导出上限 10 万行", "导出文件名包含导出时间戳"),
        "acceptance_criteria": ("可导出 Excel 格式", "可导出 CSV 格式", "超限时提示上限"),
        "risk_level": RiskLevel.LOW,
        "confidence": 0.90,
    },
    {
        "title": "权限分级管理",
        "description": "系统应支持按角色分配功能访问权限，管理员可管理角色和权限。",
        "requirement_type": RequirementType.PERMISSION,
        "user_role": "系统管理员",
        "scenario": "管理员在权限管理页面为角色分配可访问的功能模块。",
        "expected_behavior": "权限变更即时生效，被撤销权限的用户刷新页面后无法访问对应功能。",
        "business_rules": ("默认角色不可删除", "权限变更需记录审计日志"),
        "acceptance_criteria": ("可创建和编辑角色", "可分配功能权限", "权限变更后用户权限即时刷新"),
        "risk_level": RiskLevel.MEDIUM,
        "confidence": 0.85,
    },
    {
        "title": "操作审计日志",
        "description": "所有关键业务操作需记录审计日志，包含操作人、时间、操作类型和结果。",
        "requirement_type": RequirementType.NON_FUNCTIONAL,
        "scenario": "用户执行关键操作（如创建、修改、删除）时系统自动记录审计日志。",
        "expected_behavior": "审计日志不可删除、不可修改，支持按时间和操作类型筛选查询。",
        "business_rules": ("审计日志保留至少 1 年", "敏感数据在日志中脱敏处理"),
        "acceptance_criteria": ("关键操作均可追溯", "日志不可删除", "支持按条件筛选"),
        "risk_level": RiskLevel.MEDIUM,
        "confidence": 0.88,
    },
    {
        "title": "并发数据一致性",
        "description": "多用户同时编辑同一数据时需通过乐观锁或悲观锁确保一致性，避免数据覆盖。",
        "requirement_type": RequirementType.NON_FUNCTIONAL,
        "user_role": "所有用户",
        "scenario": "用户 A 和用户 B 同时编辑同一条记录并提交。",
        "expected_behavior": "后提交的用户收到版本冲突提示，可选择覆盖或刷新后重新编辑。",
        "business_rules": ("使用版本号实现乐观锁", "冲突时保留两个版本供对比"),
        "acceptance_criteria": ("同时编辑时后提交者收到冲突提示", "不会出现数据静默覆盖"),
        "risk_level": RiskLevel.HIGH,
        "confidence": 0.75,
    },
    {
        "title": "外部系统接口对接",
        "description": "需求文档提到需与 CRM 系统对接，但未明确对接方式和数据字段映射。",
        "requirement_type": RequirementType.INTEGRATION,
        "user_role": "系统集成工程师",
        "scenario": "待澄清——文档仅提及'与 CRM 对接'，未说明具体接口规范。",
        "expected_behavior": "待澄清——需确认对接方式（API/文件/MQ）和数据范围。",
        "business_rules": (),
        "acceptance_criteria": ("需澄清对接方式", "需确认数据字段映射", "需明确错误处理策略"),
        "risk_level": RiskLevel.HIGH,
        "confidence": 0.50,
    },
]

_FAKE_EVIDENCE_TEXTS = [
    "需求文档第 2.1 节：'用户需通过用户名和密码登录系统，支持记住登录状态。'",
    "需求文档第 3.3 节：'系统应支持导出查询结果为 Excel 或 CSV 格式。'",
    "需求文档第 4.1 节：'系统应支持基于角色的访问控制（RBAC）。'",
    "需求文档第 5.2 节：'所有关键操作需记录审计日志，保留期不少于 1 年。'",
    "需求文档第 6.1 节：'系统应支持多用户并发操作，采用乐观锁避免数据冲突。'",
    "需求文档第 7.4 节：'系统需与现有 CRM 系统对接。'——未说明具体对接方式或数据范围。",
]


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
    # list of (document_id, document_version_id)
    document_version_entries: list[tuple[UUID, UUID]] | None = None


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
        """保存文档准备阶段输入。不推进阶段，不创建 ReviewRun。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(input.project_id, input.work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {input.work_order_id} 不存在")

            if wo.phase is not WorkOrderPhase.DOCUMENT_PREPARATION:
                raise ConflictError("当前阶段不是文档准备，无法保存")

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

            # 写入 fake 需求
            req_count = self._write_fake_requirements(uow, pid, rid)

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
            wo = uow.work_orders.get_by_id(pid, wo_id)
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
    ) -> None:  # type: ignore[arg-type]  # dynamic edit payload
        """保存人工编辑后的 AI 结果。更新 Requirement 的 title 和 RequirementVersion 的内容。"""
        uow = self._uow_factory()
        with uow:
            wo = uow.work_orders.get_by_id(project_id, work_order_id)
            if wo is None:
                raise NotFoundError(f"WorkOrder {work_order_id} 不存在")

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
                        req_data.get("requirement_type", current_v.requirement_type.value)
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
                        req_data.get("business_rules", []) or list(current_v.business_rules)
                    ),
                    acceptance_criteria=tuple(
                        req_data.get("acceptance_criteria", [])
                        or list(current_v.acceptance_criteria)
                    ),
                    risk_level=RiskLevel(req_data.get("risk_level", current_v.risk_level.value)),
                    confidence=float(req_data["confidence"])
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
        self, uow: UnitOfWork, project_id: UUID, review_run_id: UUID
    ) -> int:
        """写入 fake 需求数据到数据库，含 Evidence。

        如果有关联文档版本：为每条需求创建 Evidence 记录并链接。
        如果没有关联文档：不创建 Evidence，API 侧显示\"无文档来源\"。
        """
        # 获取关联的文档版本
        sources = uow.review_runs.list_sources(project_id, review_run_id)
        has_documents = len(sources) > 0

        version_ids: list[UUID] = []

        for i, data in enumerate(_FAKE_REQUIREMENTS):
            req_id = uuid4()
            origin_key = f"WO_FAKE_R{i + 1:03d}"
            requirement = Requirement(
                project_id=project_id,
                origin_key=origin_key,
                id=req_id,
                created_by_review_run_id=review_run_id,
            )
            version_id = uuid4()
            version = RequirementVersion(
                project_id=project_id,
                requirement_id=req_id,
                version_number=1,
                title=data["title"],
                requirement_type=data["requirement_type"],
                id=version_id,
                review_run_id=review_run_id,
                description=data["description"],
                user_role=data.get("user_role"),
                scenario=data.get("scenario"),
                expected_behavior=data["expected_behavior"],
                business_rules=data.get("business_rules", ()),
                acceptance_criteria=data.get("acceptance_criteria", ()),
                risk_level=data.get("risk_level", RiskLevel.MEDIUM),
                confidence=data.get("confidence"),
            )
            uow.requirements.create_with_initial_version(requirement, version)
            version_ids.append(version_id)

        # 如果有文档，为每条需求创建 Evidence
        if has_documents:
            self._write_fake_evidence(uow, project_id, review_run_id, sources, version_ids)

        return len(_FAKE_REQUIREMENTS)

    @staticmethod
    def _write_fake_evidence(
        uow: UnitOfWork,
        project_id: UUID,
        review_run_id: UUID,
        sources: list[ReviewRunSource],
        version_ids: list[UUID],
    ) -> None:
        """为每条 fake 需求创建 Evidence 并链接。"""
        from reqpilot.domain.enums import EvidenceRelation
        from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence

        evidence_records: list[Evidence] = []
        for i in range(len(version_ids)):
            version_id = version_ids[i]
            # 轮转使用关联文档版本
            src = sources[i % len(sources)]
            ev = Evidence(
                project_id=project_id,
                review_run_id=review_run_id,
                document_id=src.document_id,
                document_version_id=src.document_version_id,
                chunk_id=uuid4(),
                chunk_index=i,
                text_snapshot=_FAKE_EVIDENCE_TEXTS[i % len(_FAKE_EVIDENCE_TEXTS)],
                reference_snapshot=f"E{i + 1}",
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
