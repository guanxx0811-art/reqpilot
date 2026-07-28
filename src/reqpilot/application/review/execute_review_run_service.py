"""ExecuteReviewRunService：P5-B3e 集成协调服务。

两阶段执行租约：
1. claim(input) → ReviewExecutionLease
2. execute_claimed(lease) → ExecuteReviewRunResult（含 AWAITING_REVIEW）
finalize_to_awaiting_review(lease) → 恢复 finalization 失败。

不实现后台 heartbeat。不修改 P5-B3c/P5-B3d 内部实现。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.review.assess_review_risk_service import AssessReviewRiskService
from reqpilot.application.review.detect_issues_service import DetectIssuesService
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractionResult,
    ExtractRequirementCandidatesInput,
    ExtractRequirementCandidatesService,
)
from reqpilot.application.review.generate_review_report_service import (
    GenerateReviewReportService,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistenceResult,
    PersistRequirementCandidatesService,
)
from reqpilot.application.review.persist_review_analysis_service import (
    PersistAnalysisResult,
    PersistReviewAnalysisService,
)
from reqpilot.domain.enums import ReviewRunStatus, RiskLevel
from reqpilot.domain.errors import (
    StaleProcessingConflictError,
)

# ------------------------------------------------------------------ #
# Error codes（仅 coordinator 成功 claim 后使用）
# ------------------------------------------------------------------ #

ERROR_CODE_EXTRACTION_FAILED = "review_extraction_failed"
ERROR_CODE_PERSISTENCE_FAILED = "review_persistence_failed"
ERROR_CODE_ANALYSIS_FAILED = "review_analysis_failed"
ERROR_CODE_EXECUTION_FAILED = "review_execution_failed"

_SAFE_MSG_EXTRACTION_FAILED = "Requirement extraction failed, pipeline interrupted"
_SAFE_MSG_PERSISTENCE_FAILED = "Requirement persistence failed, pipeline interrupted"
_SAFE_MSG_ANALYSIS_FAILED = "Analysis pipeline failed, pipeline interrupted"
_SAFE_MSG_EXECUTION_FAILED = "Review execution failed, pipeline interrupted"


# ------------------------------------------------------------------ #
# 公开值对象
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class ExecuteReviewRunInput:
    """ExecuteReviewRunService 输入。"""

    project_id: UUID
    review_run_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")


@dataclass(frozen=True, slots=True)
class ReviewExecutionLease:
    """执行租约——claim 成功后返回。

    processing_token 不进入 repr，防止日志泄漏。
    """

    project_id: UUID
    review_run_id: UUID
    processing_token: UUID = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, UUID):
            raise ValueError("project_id 必须为 UUID")
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.processing_token, UUID):
            raise ValueError("processing_token 必须为 UUID")


@dataclass(frozen=True, slots=True)
class ExecuteReviewRunResult:
    """execute_claimed 的成功结果。

    不含 token/lease/error_code/error_message。
    resulting_status 为 AWAITING_REVIEW（高风险）或 COMPLETED（低/中风险）。
    """

    review_run_id: UUID
    resulting_status: ReviewRunStatus
    extraction_result: ExtractionResult
    persistence_result: PersistenceResult
    analysis_result: PersistAnalysisResult | None = None
    risk_level: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.review_run_id, UUID):
            raise ValueError("review_run_id 必须为 UUID")
        if not isinstance(self.resulting_status, ReviewRunStatus):
            raise ValueError("resulting_status 必须为 ReviewRunStatus")


# ------------------------------------------------------------------ #
# Coordinator
# ------------------------------------------------------------------ #


class ExecuteReviewRunService:
    """P5-B3e 集成协调服务——claim → B3c → B3d(claimed) → AWAITING_REVIEW。"""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        extract_service: ExtractRequirementCandidatesService,
        persist_service: PersistRequirementCandidatesService,
        detect_issues_service: DetectIssuesService | None = None,
        assess_risk_service: AssessReviewRiskService | None = None,
        generate_report_service: GenerateReviewReportService | None = None,
        persist_analysis_service: PersistReviewAnalysisService | None = None,
        stale_timeout: timedelta,
    ) -> None:
        if stale_timeout <= timedelta(0):
            raise ValueError("stale_timeout 必须 > 0")
        self._uow_factory = uow_factory
        self._extract_service = extract_service
        self._persist_service = persist_service
        self._detect_issues_service = detect_issues_service
        self._assess_risk_service = assess_risk_service
        self._generate_report_service = generate_report_service
        self._persist_analysis_service = persist_analysis_service
        self._stale_timeout = stale_timeout

    # ------------------------------------------------------------------ #
    # 公开方法
    # ------------------------------------------------------------------ #

    def claim(self, input: ExecuteReviewRunInput) -> ReviewExecutionLease:
        """Claim ReviewRun → ReviewExecutionLease。

        claim 失败原样传播异常。不调用 fail_execution。
        """
        token = uuid4()
        stale_before = datetime.now(UTC) - self._stale_timeout

        with self._uow_factory() as uow:
            uow.review_runs.claim_for_execution(
                input.project_id, input.review_run_id, token, stale_before
            )
            uow.commit()

        return ReviewExecutionLease(
            project_id=input.project_id,
            review_run_id=input.review_run_id,
            processing_token=token,
        )

    def execute_claimed(
        self,
        lease: ReviewExecutionLease,
    ) -> ExecuteReviewRunResult:
        """执行完整管线：入口 renew → B3c → B3d(claimed fence) → AWAITING_REVIEW。

        finalization 失败时不调用 fail_execution——caller 持有 lease 可重试
        finalize_to_awaiting_review。

        StaleProcessingConflictError 在任何阶段发生均直接传播，不调用 fail_execution。
        """
        pid = lease.project_id
        rid = lease.review_run_id
        token = lease.processing_token

        # ── 步骤 1: 验证 lease 值对象 ──
        _assert_valid_lease(lease)

        # ── 步骤 2: 入口同步 renew ──
        self._renew_or_raise(pid, rid, token)

        # ── 步骤 3: B3c（异常路径见 _handle_execution_failure）──
        try:
            extraction_result = self._extract_service.execute(
                ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
            )
        except Exception as primary_error:
            self._handle_execution_failure(
                pid,
                rid,
                token,
                primary_error,
                ERROR_CODE_EXTRACTION_FAILED,
                _SAFE_MSG_EXTRACTION_FAILED,
            )
            raise  # unreachable, _handle_execution_failure always re-raises

        # ── 步骤 4: B3d claimed（同事务 fence + persistence）──
        try:
            persistence_result = self._persist_service.execute_claimed(extraction_result, token)
        except StaleProcessingConflictError:
            raise
        except Exception as primary_error:
            self._handle_execution_failure(
                pid,
                rid,
                token,
                primary_error,
                ERROR_CODE_PERSISTENCE_FAILED,
                _SAFE_MSG_PERSISTENCE_FAILED,
            )
            raise  # unreachable

        # ── 步骤 5: 分析流水线（Issue 检测 → 风险评估 → 报告生成 → 持久化）──
        analysis_result = None
        risk_level: RiskLevel | None = None

        if (
            self._detect_issues_service is not None
            and self._assess_risk_service is not None
            and self._generate_report_service is not None
            and self._persist_analysis_service is not None
        ):
            try:
                issue_catalog = self._detect_issues_service.execute(
                    project_id=pid,
                    requirement_catalog=extraction_result.candidate_catalog,
                    citation_catalog=extraction_result.citation_catalog,
                )

                risk_level = self._assess_risk_service.execute(issue_catalog)

                report = self._generate_report_service.execute(
                    issue_catalog=issue_catalog,
                    citation_catalog=extraction_result.citation_catalog,
                )

                analysis_result = self._persist_analysis_service.execute(
                    project_id=pid,
                    review_run_id=rid,
                    issue_catalog=issue_catalog,
                    citation_catalog=extraction_result.citation_catalog,
                    persistence_result=persistence_result,
                    report=report,
                    risk_level=risk_level,
                )
            except StaleProcessingConflictError:
                raise
            except Exception as primary_error:
                self._handle_execution_failure(
                    pid,
                    rid,
                    token,
                    primary_error,
                    ERROR_CODE_ANALYSIS_FAILED,
                    _SAFE_MSG_ANALYSIS_FAILED,
                )
                raise

        # ── 步骤 6: 根据风险等级写入最终状态 ──
        resulting_status: ReviewRunStatus
        if analysis_result is None:
            # P5-B4 兼容：无分析流水线时始终进入人工审核
            resulting_status = ReviewRunStatus.AWAITING_REVIEW
        elif risk_level is not None and risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            resulting_status = ReviewRunStatus.AWAITING_REVIEW
        else:
            resulting_status = ReviewRunStatus.COMPLETED

        try:
            if resulting_status is ReviewRunStatus.COMPLETED:
                self._complete_or_raise(pid, rid, token)
            else:
                self._ensure_awaiting_or_raise(pid, rid, token)
        except StaleProcessingConflictError:
            raise
        except Exception:
            raise

        # ── 步骤 7: 返回成功 result ──
        return ExecuteReviewRunResult(
            review_run_id=rid,
            resulting_status=resulting_status,
            extraction_result=extraction_result,
            persistence_result=persistence_result,
            analysis_result=analysis_result,
            risk_level=risk_level.value if risk_level else None,
        )

    def finalize_to_awaiting_review(
        self,
        lease: ReviewExecutionLease,
    ) -> ReviewRunStatus:
        """恢复 finalization 失败——仅调用 ensure_awaiting_review。

        适用场景：
        - B3d 已 commit，但 execute_claimed 中 ensure_awaiting_review 失败。
        - commit outcome unknown 的幂等重试。
        """
        _assert_valid_lease(lease)
        self._ensure_awaiting_or_raise(
            lease.project_id, lease.review_run_id, lease.processing_token
        )
        return ReviewRunStatus.AWAITING_REVIEW

    # ------------------------------------------------------------------ #
    # 内部辅助
    # ------------------------------------------------------------------ #

    def _renew_or_raise(self, pid: UUID, rid: UUID, token: UUID) -> None:
        """入口同步 renew——使用独立 fresh UoW。失败时原样传播。"""
        with self._uow_factory() as uow:
            uow.review_runs.renew_execution_lease(pid, rid, token)
            uow.commit()

    def _ensure_awaiting_or_raise(self, pid: UUID, rid: UUID, token: UUID) -> None:
        """原子 ensure AWAITING_REVIEW——使用独立 fresh UoW。"""
        with self._uow_factory() as uow:
            uow.review_runs.ensure_awaiting_review(pid, rid, token)
            uow.commit()

    def _complete_or_raise(self, pid: UUID, rid: UUID, token: UUID) -> None:
        """原子 complete——使用独立 fresh UoW。"""
        with self._uow_factory() as uow:
            uow.review_runs.complete(pid, rid, token)
            uow.commit()

    def _handle_execution_failure(
        self,
        pid: UUID,
        rid: UUID,
        token: UUID,
        primary_error: Exception,
        error_code: str,
        error_message: str,
    ) -> None:
        """B3c 或 B3d 失败时的 best-effort fail_execution。

        - fail_execution 成功：重抛 primary_error（保留原 traceback）。
        - fail_execution 自身失败（非 stale）：raise state_error from primary_error。
        - fail_execution 返回 StaleProcessingConflictError：
          传播 stale error，primary_error 在 __cause__。
        """
        try:
            with self._uow_factory() as uow:
                uow.review_runs.fail_execution(pid, rid, token, error_code, error_message)
                uow.commit()
        except StaleProcessingConflictError as state_error:
            raise state_error from primary_error
        except Exception as state_error:
            raise state_error from primary_error
        else:
            raise


def _assert_valid_lease(lease: ReviewExecutionLease) -> None:
    """防御性校验 lease 值对象。"""
    if not isinstance(lease, ReviewExecutionLease):
        raise ValueError("lease 必须为 ReviewExecutionLease")
