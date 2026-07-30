"""Phase 10A-2 核心链路集成测试——从文档准备到提交人工审核。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.services.work_order_ai_service import (
    SaveDocumentPreparationInput,
    WorkOrderAIService,
)
from reqpilot.domain.enums import (
    ReviewRunStatus,
    WorkOrderPhase,
    WorkOrderStatus,
)
from reqpilot.domain.work_orders.entity import WorkOrder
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
    def test_creates_review_and_requirements(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        result = _make_svc(uow_factory, s).start_ai_review(pid, wo.id)
        assert result.review_run_id is not None
        assert result.review_run_status == ReviewRunStatus.COMPLETED.value
        assert result.requirements_count == 6

    def test_advances_work_order(
        self, db_session: Session, uow_factory: Callable[[], UnitOfWork]
    ) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        _make_svc(uow_factory, s).start_ai_review(pid, wo.id)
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


class TestAIReviewListAndDetail:
    def test_list_reviews(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        svc.start_ai_review(pid, wo.id)
        reviews = svc.list_ai_reviews(pid, wo.id)
        assert len(reviews) >= 1

    def test_get_detail(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = svc.start_ai_review(pid, wo.id)
        detail = svc.get_ai_review_detail(pid, wo.id, result.review_run_id)
        assert len(detail.requirements) == 6


class TestEditAIResults:
    def test_edit_single(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        result = svc.start_ai_review(pid, wo.id)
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
        r1 = svc.start_ai_review(pid, wo.id)
        svc.start_ai_review(pid, wo.id)  # noqa: F841
        updated = svc.select_review_run(pid, wo.id, r1.review_run_id)
        assert updated.current_review_run_id == r1.review_run_id


class TestSubmitForHumanReview:
    def test_success(self, db_session: Session, uow_factory: Callable[[], UnitOfWork]) -> None:
        s = db_session
        pid = _ensure_project(s)
        wo = _create_work_order(s, pid)

        svc = _make_svc(uow_factory, s)
        svc.start_ai_review(pid, wo.id)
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
        svc.start_ai_review(pid, wo.id)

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
        result = svc.start_ai_review(pid, wo.id)
        assert result.requirements_count == 6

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
