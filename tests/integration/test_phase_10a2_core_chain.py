"""Phase 10A-2 核心链路集成测试——从文档准备到提交人工审核。

测试执行路径：API 入队 → worker claim → fake 执行 → completed。
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.work_order_ai_service import (
    SaveDocumentPreparationInput,
    StartAIReviewResult,
    WorkOrderAIService,
)
from reqpilot.domain.enums import (
    ReviewRunStatus,
    WorkOrderPhase,
    WorkOrderStatus,
)
from reqpilot.domain.reviews.workflow_execution import WorkflowExecutionStatus
from reqpilot.domain.work_orders.entity import WorkOrder
from reqpilot.infrastructure.database.models.document import DocumentRecord
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord
from reqpilot.infrastructure.database.models.project import ProjectRecord
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.work_order_repository import (
    SqlAlchemyWorkOrderRepository,
)


def _ensure_project(s: Session) -> UUID:
    existing = s.query(ProjectRecord).filter(ProjectRecord.name == "_test_10a2").first()
    if existing:
        return existing.id
    pid = uuid4()
    s.add(ProjectRecord(id=pid, name="_test_10a2", description="10A-2", status="active"))
    s.flush()
    return pid


def _create_real_document_version(s: Session, project_id: UUID) -> tuple[UUID, UUID]:
    """创建真实 Document + DocumentVersion 记录（满足 FK 约束）。"""
    doc_id = uuid4()
    dv_id = uuid4()
    s.add(DocumentRecord(id=doc_id, project_id=project_id, title="_test_doc", status="active"))
    s.flush()
    s.add(
        DocumentVersionRecord(
            id=dv_id,
            project_id=project_id,
            document_id=doc_id,
            version_number=1,
            document_type="pasted",
            source_kind="pasted_text",
            parse_status="ready",
            index_status="ready",
        )
    )
    s.flush()
    return doc_id, dv_id


def _create_work_order(s: Session, project_id: UUID) -> WorkOrder:
    repo = SqlAlchemyWorkOrderRepository(s)
    wo = WorkOrder(
        id=uuid4(),
        project_id=project_id,
        family_id=uuid4(),
        workflow_version=1,
        name="10A-2 测试工作单",
        original_requirement="测试原始需求内容",
        phase=WorkOrderPhase.DOCUMENT_PREPARATION,
        status=WorkOrderStatus.DRAFT,
    )
    return repo.create(wo)


def _make_svc(uow_factory: Callable[[], UnitOfWork], s: Session) -> WorkOrderAIService:
    return WorkOrderAIService(
        uow_factory=uow_factory,
        version_repo=SqlAlchemyDocumentVersionRepository(s),
    )


def _enqueue_and_execute(svc: WorkOrderAIService, pid: UUID, wo_id: UUID) -> StartAIReviewResult:
    """模拟完整流程：API 入队 → worker 执行。"""
    enqueue_result = svc.start_ai_review(pid, wo_id)
    assert enqueue_result.review_run_status == ReviewRunStatus.PENDING.value
    assert enqueue_result.workflow_status == WorkflowExecutionStatus.QUEUED.value
    assert enqueue_result.requirements_count == 0

    # Worker 执行
    exec_result = svc.execute_pending_work_order_review()
    assert exec_result is not None
    assert exec_result.review_run_status == ReviewRunStatus.COMPLETED.value
    assert exec_result.requirements_count >= 3  # 基于输入动态生成，至少 3 条
    return exec_result


class TestDocumentPreparation:
    def test_save_fields(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wo.id,
                name="更新后的名称",
                original_requirement="更新后的需求",
                ai_review_goal="测试评审目标",
            )
        )
        assert result.name == "更新后的名称"
        assert result.phase is WorkOrderPhase.DOCUMENT_PREPARATION

    def test_rejects_wrong_phase(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)
        repo = SqlAlchemyWorkOrderRepository(s)
        object.__setattr__(wo, "phase", WorkOrderPhase.AI_REVIEW)
        object.__setattr__(wo, "status", WorkOrderStatus.AI_REVIEW_PENDING_CONFIRMATION)
        repo.update(wo)

        from reqpilot.domain.errors import ConflictError

        with pytest.raises(ConflictError, match="当前阶段不是文档准备"):
            _make_svc(uow_factory, s).save_document_preparation(
                SaveDocumentPreparationInput(project_id=pid, work_order_id=wo.id, name="尝试")
            )


class TestStartAIReview:
    def test_enqueue_creates_queued_state(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """API 入队后 ReviewRun 为 PENDING，WO 状态为 AI_REVIEW_QUEUED。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = svc.start_ai_review(pid, wo.id)
        assert result.review_run_id is not None
        assert result.review_run_status == ReviewRunStatus.PENDING.value
        assert result.workflow_status == WorkflowExecutionStatus.QUEUED.value
        assert result.requirements_count == 0

        # 验证 WO 状态
        repo = SqlAlchemyWorkOrderRepository(s)
        updated = repo.get_by_id(pid, wo.id)
        assert updated is not None
        assert updated.status is WorkOrderStatus.AI_REVIEW_QUEUED

    def test_worker_execution_completes_review(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """worker 执行后 ReviewRun COMPLETED，需求写入。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = _enqueue_and_execute(svc, pid, wo.id)
        assert result.requirements_count >= 3  # 基于输入动态生成

    def test_advances_work_order_after_execution(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        _enqueue_and_execute(svc, pid, wo.id)

        repo = SqlAlchemyWorkOrderRepository(s)
        updated = repo.get_by_id(pid, wo.id)
        assert updated is not None
        assert updated.phase is WorkOrderPhase.AI_REVIEW
        assert updated.status is WorkOrderStatus.AI_REVIEW_PENDING_CONFIRMATION

    def test_rejects_wrong_phase(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)
        repo = SqlAlchemyWorkOrderRepository(s)
        object.__setattr__(wo, "phase", WorkOrderPhase.HUMAN_REVIEW)
        object.__setattr__(wo, "status", WorkOrderStatus.AWAITING_HUMAN_REVIEW)
        repo.update(wo)

        from reqpilot.domain.errors import ConflictError

        with pytest.raises(ConflictError):
            _make_svc(uow_factory, s).start_ai_review(pid, wo.id)

    def test_concurrent_enqueue_rejected(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """同一工作单不能同时有两个 PENDING ReviewRun。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        svc.start_ai_review(pid, wo.id)  # 入队但不执行

        from reqpilot.domain.errors import ConflictError

        with pytest.raises(ConflictError, match="已有正在运行的 AI 评审"):
            svc.start_ai_review(pid, wo.id)


class TestAIReviewListAndDetail:
    def test_list_reviews(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        _enqueue_and_execute(svc, pid, wo.id)
        reviews = svc.list_ai_reviews(pid, wo.id)
        assert len(reviews) >= 1

    def test_get_detail(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = _enqueue_and_execute(svc, pid, wo.id)
        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        assert len(detail.requirements) >= 3  # 基于输入动态生成


class TestEditAIResults:
    def test_edit_single(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = _enqueue_and_execute(svc, pid, wo.id)
        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        first = dict(detail.requirements[0])
        first["title"] = "修改后的标题"

        svc.update_ai_results(pid, wo.id, result.review_run_id, [first])
        detail2 = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        assert detail2.requirements[0]["title"] == "修改后的标题"


class TestSelectReviewRun:
    def test_select(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        r1 = _enqueue_and_execute(svc, pid, wo.id)
        _ = _enqueue_and_execute(svc, pid, wo.id)
        updated = svc.select_review_run(pid, wo.id, r1.review_run_id)
        assert updated.current_review_run_id == r1.review_run_id


class TestSubmitForHumanReview:
    def test_success(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        _enqueue_and_execute(svc, pid, wo.id)
        updated = svc.submit_for_human_review(pid, wo.id)
        assert updated.phase is WorkOrderPhase.HUMAN_REVIEW
        assert updated.status is WorkOrderStatus.AWAITING_HUMAN_REVIEW

    def test_fails_without_review(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        from reqpilot.domain.errors import ConflictError

        with pytest.raises(ConflictError):
            _make_svc(uow_factory, s).submit_for_human_review(pid, wo.id)

    def test_requires_valid_review(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        _enqueue_and_execute(svc, pid, wo.id)

        repo = SqlAlchemyWorkOrderRepository(s)
        wo2 = repo.get_by_id(pid, wo.id)
        assert wo2 is not None
        object.__setattr__(wo2, "current_review_run_id", None)
        object.__setattr__(wo2, "phase", WorkOrderPhase.AI_REVIEW)
        object.__setattr__(wo2, "status", WorkOrderStatus.AI_REVIEW_PENDING_CONFIRMATION)
        repo.update(wo2)

        from reqpilot.domain.errors import ValidationError

        with pytest.raises(ValidationError):
            svc.submit_for_human_review(pid, wo.id)


class TestCoreChainIntegration:
    def test_full_chain(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wo.id,
                name="完整链路",
                original_requirement="完整需求",
            )
        )
        result = _enqueue_and_execute(svc, pid, wo.id)
        assert result.requirements_count >= 3  # 基于输入动态生成

        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        first = dict(detail.requirements[0])
        first["title"] = "编辑后"
        svc.update_ai_results(pid, wo.id, result.review_run_id, [first])

        detail2 = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        assert detail2.requirements[0]["title"] == "编辑后"

        updated = svc.submit_for_human_review(pid, wo.id)
        assert updated.phase is WorkOrderPhase.HUMAN_REVIEW

    def test_document_version_association(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        fake_doc_id = uuid4()
        fake_dv_id = uuid4()
        svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wo.id,
                document_version_entries=[(fake_doc_id, fake_dv_id)],
            )
        )
        infos = svc.get_document_versions(pid, wo.id)
        assert len(infos) == 1
        assert infos[0]["document_id"] == str(fake_doc_id)

    def test_queue_then_worker_execution_path(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """验证完整执行路径：API 入队 → QUEUED 状态 → worker 执行 → COMPLETED。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)

        # Step 1: API 入队
        enqueue = svc.start_ai_review(pid, wo.id)
        assert enqueue.review_run_status == ReviewRunStatus.PENDING.value
        assert enqueue.workflow_status == WorkflowExecutionStatus.QUEUED.value

        # Step 2: 验证 queue 中有任务
        repo = SqlAlchemyWorkOrderRepository(s)
        wo_queued = repo.get_by_id(pid, wo.id)
        assert wo_queued is not None
        assert wo_queued.status is WorkOrderStatus.AI_REVIEW_QUEUED

        # Step 3: 此时不能提交人工审核（ReviewRun 还未完成）
        from reqpilot.domain.errors import ConflictError

        with pytest.raises(ConflictError):
            svc.submit_for_human_review(pid, wo.id)

        # Step 4: Worker 执行
        exec_result = svc.execute_pending_work_order_review()
        assert exec_result is not None
        assert exec_result.requirements_count >= 3  # 基于输入动态生成

        # Step 5: 验证完成后状态
        wo_done = repo.get_by_id(pid, wo.id)
        assert wo_done is not None
        assert wo_done.status is WorkOrderStatus.AI_REVIEW_PENDING_CONFIRMATION

        # Step 6: 现在可以提交人工审核
        updated = svc.submit_for_human_review(pid, wo.id)
        assert updated.phase is WorkOrderPhase.HUMAN_REVIEW


class TestWorkerCancellationRegression:
    def test_cancelling_work_order_cancels_queued_execution(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """worker 取消 checkpoint：CANCELLING 工作单不执行正常 AI review 路径。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)
        svc = _make_svc(uow_factory, s)

        # 入队：QUEUED execution + WO AI_REVIEW_QUEUED
        enq = svc.start_ai_review(pid, wo.id)
        assert enq.workflow_status == WorkflowExecutionStatus.QUEUED.value

        # 模拟作废运行中工作单后的 CANCELLING 状态
        repo = SqlAlchemyWorkOrderRepository(s)
        cancelling = repo.get_by_id(pid, wo.id)
        assert cancelling is not None
        object.__setattr__(cancelling, "status", WorkOrderStatus.CANCELLING)
        repo.update(cancelling)

        # worker 执行：取消 checkpoint 应触发，不进入正常 review 路径
        result = svc.execute_pending_work_order_review()
        assert result is None

        # 工作单应进入 CANCELLED
        final = repo.get_by_id(pid, wo.id)
        assert final is not None
        assert final.status is WorkOrderStatus.CANCELLED

        # WorkflowExecution 应进入 FAILED（cancelled）
        with uow_factory() as uow:
            ex = uow.workflow_executions.get_by_id(pid, enq.workflow_execution_id)
            assert ex is not None
            assert ex.status is WorkflowExecutionStatus.FAILED
            assert ex.last_error_code == "cancelled"
            assert ex.last_error_message == "WorkOrder cancelled"


class TestEvidence:
    """检查点 3：Evidence 持久化。"""

    def test_evidence_created_with_documents(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """关联 DocumentVersion 时生成持久化 Evidence。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)
        doc_id, dv_id = _create_real_document_version(s, pid)

        svc = _make_svc(uow_factory, s)
        svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wo.id,
                document_version_entries=[(doc_id, dv_id)],
            )
        )
        result = _enqueue_and_execute(svc, pid, wo.id)
        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)

        # 每条需求应有 evidence
        for req in detail.requirements:
            evidence = req.get("evidence")
            assert isinstance(evidence, list)
            assert len(evidence) >= 1
            ev = evidence[0]  # type: ignore[index]
            assert isinstance(ev, dict)
            assert "document_id" in ev
            assert "text_snippet" in ev

    def test_no_evidence_without_documents(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """无关联文档时不伪造 Evidence。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = _enqueue_and_execute(svc, pid, wo.id)
        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)

        for req in detail.requirements:
            evidence = req.get("evidence")
            assert isinstance(evidence, list)
            assert len(evidence) == 0  # 无文档 → 无 evidence

    def test_evidence_survives_edit(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        """编辑 AI 结果后 Evidence 不丢失。"""
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)
        doc_id, dv_id = _create_real_document_version(s, pid)

        svc = _make_svc(uow_factory, s)
        svc.save_document_preparation(
            SaveDocumentPreparationInput(
                project_id=pid,
                work_order_id=wo.id,
                document_version_entries=[(doc_id, dv_id)],
            )
        )
        result = _enqueue_and_execute(svc, pid, wo.id)

        # 编辑第一条需求
        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        first = dict(detail.requirements[0])
        first["title"] = "修改后标题"
        svc.update_ai_results(pid, wo.id, result.review_run_id, [first])

        # Evidence 应继续存在
        detail2 = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        evidence = detail2.requirements[0].get("evidence")
        assert isinstance(evidence, list)
        assert len(evidence) >= 1
