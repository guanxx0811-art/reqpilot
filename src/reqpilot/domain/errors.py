"""领域异常，供 Application 与 API 层转换。"""

from __future__ import annotations


class DomainError(Exception):
    """领域错误基类。"""


class NotFoundError(DomainError):
    """资源不存在或跨项目访问。"""


class ConflictError(DomainError):
    """资源冲突，如版本号重复。"""


class ValidationError(DomainError):
    """业务校验失败。"""


class IllegalStateTransitionError(DomainError):
    """状态机非法转换。"""


class StaleProcessingConflictError(DomainError):
    """processing_token 不匹配，当前状态已被更新任务覆盖。"""


class StaleGenerationConflictError(DomainError):
    """checkpoint_generation CAS 失败，执行已被另一 claimant 获取。"""


class StorageError(DomainError):
    """文件存储错误基类。"""


class StorageWriteFailedError(StorageError):
    """文件落盘失败。

    同步落盘失败补偿规则（B1 建立，由后续 IngestionService 实施）：
    DocumentVersion 创建后若 Storage 写入失败，必须将 parse_status=failed、
    parse_error=storage_write_failed、index_status=not_indexed，清除 processing
    token/time，清理临时文件，不留下永久 pending，不删除已创建的历史 Version，
    API 不返回 202。
    """


class StorageConflictError(StorageError):
    """目标不可变版本文件已存在且内容 hash 不同。"""


class StoragePathViolationError(StorageError):
    """解析后的物理路径越出 storage_root。"""


class EmbeddingError(DomainError):
    """Embedding 网关错误。"""


class ChunkIndexError(DomainError):
    """向量索引（Qdrant）错误。"""


class RetrievalSchemaError(DomainError):
    """检索索引 schema 缺失或不兼容，需显式 upgrade 或重建。

    与 ChunkIndexError 区分：后者表示 Qdrant 操作失败，前者表示 collection
    缺少检索所需的 named sparse vector 配置（例如 Phase 2 既有 collection 尚未
    升级），调用方应显式执行 upgrade_sparse_schema 或重建，不得自动删除/重建。
    """


class SparseEncodingError(DomainError):
    """客户端 lexical sparse encoding 失败。

    包括空输入、collision、非法参数等；不包含 Qdrant 写入错误。
    """


# ------------------------------------------------------------------ #
# Phase 3 B5：模型网关错误
# ------------------------------------------------------------------ #


class ModelGatewayError(DomainError):
    """模型网关错误基类。"""


class ModelConfigurationError(ModelGatewayError):
    """缺少 API key、非法 endpoint/model 配置等。"""


class ModelAuthenticationError(ModelGatewayError):
    """HTTP 401/403。"""


class ModelTransientError(ModelGatewayError):
    """可重试的临时错误基类——连接失败、超时、5xx。"""


class ModelRateLimitError(ModelTransientError):
    """HTTP 429。"""


class ModelProtocolError(ModelGatewayError):
    """JSON 结构非法、schema 不匹配、index 不一致等协议错误。"""


class ModelEmptyResponseError(ModelProtocolError):
    """模型返回空 content（content 为 null、空字符串或缺失）。

    用于 Brainstorm / Story generation 等结构化输出场景——
    模型 HTTP 200 但 message.content 不可用。
    调用方不得将此视为可重试的瞬时错误，也不得回退到 Fake。
    """


class ModelInvalidOutputError(ModelGatewayError):
    """模型 HTTP 协议正常，但业务输出不可使用。

    仅用于：rewritten_query 空白或超长。不用于 JSON 解析失败或 schema 不匹配。
    """


class RerankInputLimitError(ModelGatewayError):
    """Rerank 输入超过配置限制——仅用于 query/文档数量/文档长度超限。

    不用于 project_id 不一致、duplicate chunk_id、响应损坏。
    """


class ModelSchemaValidationError(ModelGatewayError):
    """供应商响应可解析，但不符合调用方要求的 Pydantic output_schema。

    与 ModelProtocolError 区分：
    - ModelProtocolError：HTTP 响应结构损坏、非 JSON、envelope 错误。
    - ModelSchemaValidationError：得到有效 JSON 对象，但 Pydantic 校验失败
      （extra field、missing field、字段类型错误、业务 validator 失败）。

    与 ModelInvalidOutputError 区分：
    - ModelInvalidOutputError：保留现有 Query Rewrite 业务内容不可用语义，
      表示模型输出在业务上无效（空白、超长等），而非 schema 不匹配。
    """


class ModelOutputTruncatedError(ModelGatewayError):
    """模型输出因 max_tokens 限制被截断（finish_reason=length）。

    调用方可据此决定是否重试并提高 max_tokens，或向用户反馈需要简化请求。
    即使 content 能部分解析，也不直接使用截断结果。
    """


# ------------------------------------------------------------------ #
# Phase 10B1：AI 需求助手错误
# ------------------------------------------------------------------ #


class BrainstormError(DomainError):
    """AI 需求助手领域错误基类。"""


class SessionNotFoundError(BrainstormError):
    """会话不存在或跨项目访问。"""


class SessionProjectMismatchError(BrainstormError):
    """会话 project_id 与请求 project_id 不匹配。"""


class SessionAlreadyBoundError(BrainstormError):
    """会话已绑定项目，不可再次绑定。"""


class SessionArchivedError(BrainstormError):
    """归档会话不可修改。"""


class SkillNotRegisteredError(BrainstormError):
    """Skill 未在 registry 中注册。"""


class SkillRunAlreadyActiveError(BrainstormError):
    """同一会话已有活跃 SkillRun。"""


class SkillRunNotFoundError(BrainstormError):
    """SkillRun 不存在。"""


class SkillRunNotCancellableError(BrainstormError):
    """SkillRun 当前状态不可取消。"""


class StaleSkillResultError(BrainstormError):
    """Skill 结果已被更新的 intent 取代。"""


class RequestIdPayloadConflictError(BrainstormError):
    """相同 request_id 但 payload fingerprint 不同。"""


# Phase 10B1-B：结构化结论与上下文错误


class TemporarySessionContextForbiddenError(BrainstormError):
    """临时会话禁止添加项目上下文。"""


class ContextResourceNotFoundError(BrainstormError):
    """上下文资源不存在或无权访问。"""


class ContextResourceProjectMismatchError(BrainstormError):
    """上下文资源不属于会话绑定项目。"""


class ContextAlreadySelectedError(BrainstormError):
    """同一资源已被选择为默认上下文（active 状态）。"""


class ContextNotSelectedError(BrainstormError):
    """尝试移除未选择的上下文资源。"""


class StructuredOutputInvalidError(BrainstormError):
    """模型输出的结构化增量 Schema 或业务规则校验失败。"""


class StructuredRetryNotAllowedError(BrainstormError):
    """当前状态不允许结构化整理重试。"""


class ConclusionNotFoundError(BrainstormError):
    """结构化结论条目不存在。"""


class ConclusionRevisionNotFoundError(BrainstormError):
    """结论修订记录不存在。"""


class ConfirmedConclusionOverwriteForbiddenError(BrainstormError):
    """AI 不能直接覆盖已确认结论。"""


class ConclusionRowVersionConflictError(BrainstormError):
    """乐观锁冲突——并发修改检测到 row_version 不匹配。"""


class RevisionAlreadyResolvedError(BrainstormError):
    """修订记录已被采纳或拒绝，不可重复操作。"""


# Phase 10B1-C：User Story 错误


class StoryBatchNotFoundError(BrainstormError):
    """GenerationBatch 不存在。"""


class StoryNotFoundError(BrainstormError):
    """UserStory 不存在或跨项目访问。"""


class StoryVersionNotFoundError(BrainstormError):
    """UserStoryVersion 不存在。"""


class StoryProjectMismatchError(BrainstormError):
    """Story project_id 与请求 project_id 不匹配。"""


class StorySessionMismatchError(BrainstormError):
    """Story session_id 与请求 session_id 不匹配。"""


class StoryDiscardedError(BrainstormError):
    """Story 已废弃，不可写入。"""


class StoryAlreadyConfirmedError(BrainstormError):
    """Story 已确认，不可重复确认。"""


class StoryAdoptedVersionRequiredError(BrainstormError):
    """操作要求存在 adopted version，但当前 Story 无 adopted version。"""


class StoryVersionAlreadyAdoptedError(BrainstormError):
    """版本已是当前 adopted version（version.id == story.adopted_version_id），不可重复 adopt。"""


class StoryVersionRowConflictError(BrainstormError):
    """乐观锁冲突——Story row_version 与 expected 不匹配。"""


class StoryVersionWrongStoryError(BrainstormError):
    """版本不属于指定 Story。"""


class StoryGenerationNotReadyError(BrainstormError):
    """确认信息不足，当前不能生成 Story。"""


class StoryGenerationAcknowledgementRequiredError(BrainstormError):
    """存在未确认项，需要用户显式 acknowledgment。"""


class StoryGenerationOutputInvalidError(BrainstormError):
    """user_story_generation Skill 输出 Schema 或业务规则校验失败。"""


class StoryGenerationEmptyResultError(BrainstormError):
    """Skill 输出 0 条有效 Story——不创建 Batch。"""


class StoryRefinementOutputInvalidError(BrainstormError):
    """user_story_refinement Skill 输出校验失败。"""


class StorySplitInvalidError(BrainstormError):
    """Split 输出无效——未产生 2+ 条 Story 或原 Story 信息丢失。"""


class StoryMergeRequiresMultipleStoriesError(BrainstormError):
    """Merge 需要至少 2 条 Story。"""


class StoryVersionSourceRefInvalidError(BrainstormError):
    """source_ref 校验失败——非法 source_type、missing field 等。"""


# Phase 10B1-D：User Story 导出错误


class StoryExportNoStoriesError(BrainstormError):
    """Session 中没有可导出的 Story。"""


class StoryExportStoryNotFoundError(BrainstormError):
    """请求的 Story 不存在或不属于当前 Session。"""


class StoryExportSessionMismatchError(BrainstormError):
    """Story 的 session_id 与请求 session_id 不匹配。"""


class StoryExportProjectMismatchError(BrainstormError):
    """导出跨越了项目边界。"""


class StoryExportDiscardedStoryError(BrainstormError):
    """选定的 Story 中包含已废弃 Story。"""


class StoryExportAdoptedVersionRequiredError(BrainstormError):
    """Story 没有 adopted version，不可导出。"""


class StoryExportAdoptedVersionNotFoundError(BrainstormError):
    """adopted_version_id 指向的版本不存在（数据完整性错误）。"""


class StoryExportWrongStoryVersionError(BrainstormError):
    """adopted version 不属于对应 Story。"""


class StoryExportInvalidScopeError(BrainstormError):
    """导出 scope 参数非法。"""


class StoryExportInvalidFormatError(BrainstormError):
    """导出 format 参数非法。"""


class StoryExportEmptySelectionError(BrainstormError):
    """selected 模式下 story_ids 为空。"""


class StoryExportXlsxContentTooLongError(BrainstormError):
    """Story 内容超过 XLSX 单元格限制。"""


class StoryExportRenderFailedError(BrainstormError):
    """Renderer 内部错误。"""


# Phase 10B1-E：WorkOrder 分组与快照错误


class WorkOrderGroupingNoStoriesError(BrainstormError):
    """没有符合分组条件的 Story。"""


class WorkOrderGroupingStoryNotFoundError(BrainstormError):
    """Story 不存在或不属于当前 Session。"""


class WorkOrderGroupingSessionMismatchError(BrainstormError):
    """Story 的 session_id 与请求 session_id 不匹配。"""


class WorkOrderGroupingProjectMismatchError(BrainstormError):
    """Story 项目归属不一致。"""


class WorkOrderGroupingStoryNotConfirmedError(BrainstormError):
    """Story status != confirmed。"""


class WorkOrderGroupingAdoptedVersionRequiredError(BrainstormError):
    """Story 无 adopted version。"""


class WorkOrderGroupingStoryDiscardedError(BrainstormError):
    """Story 已废弃。"""


class WorkOrderGroupingDuplicateStoryError(BrainstormError):
    """同一 Story 在请求中出现多次。"""


class WorkOrderGroupingMissingStoryError(BrainstormError):
    """Preview 中的 Story 未在 Confirm 中出现。"""


class WorkOrderGroupingEmptyGroupError(BrainstormError):
    """Group 中没有 Story。"""


class WorkOrderGroupingStaleError(BrainstormError):
    """Source fingerprint 不匹配，数据已变化。"""


class WorkOrderGroupingTemporarySessionError(BrainstormError):
    """临时会话不可创建 WorkOrder。"""


class WorkOrderGroupingRequestConflictError(BrainstormError):
    """相同 request_id 不同 payload。"""


class WorkOrderGroupingAlreadyCreatedError(BrainstormError):
    """Story 已有关联初始 WorkOrder。"""


class WorkOrderSnapshotNotFoundError(BrainstormError):
    """Snapshot 不存在。"""


class ProjectAccessDeniedError(BrainstormError):
    """无权访问该项目。"""
