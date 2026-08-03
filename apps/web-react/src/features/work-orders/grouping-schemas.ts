import { z } from 'zod';

// ── Phase 10B1-F3: Work Order Grouping ──

// Story summary within a group preview
export const storyGroupingSummarySchema = z.object({
  storyId: z.string().uuid(),
  storyNumber: z.number().int(),
  title: z.string(),
  status: z.string(),
  adoptedVersionId: z.string().uuid(),
  versionNumber: z.number().int(),
  containsAssumptions: z.boolean(),
});

// Single group preview
export const workOrderGroupPreviewSchema = z.object({
  groupKey: z.string(),
  suggestedTitle: z.string(),
  suggestedDescription: z.string(),
  storyIds: z.array(z.string().uuid()),
  storySummaries: z.array(storyGroupingSummarySchema),
  acceptanceCriteriaPreview: z.array(z.string()),
  assumptionsWarning: z.boolean(),
  sourceVersionIds: z.array(z.string().uuid()),
});

// Full preview response
export const workOrderGroupingPreviewSchema = z.object({
  sessionId: z.string().uuid(),
  projectId: z.string().uuid(),
  selectedStoryIds: z.array(z.string().uuid()),
  strategy: z.string(),
  groups: z.array(workOrderGroupPreviewSchema),
  warnings: z.array(z.string()),
  sourceFingerprint: z.string(),
  generatedAt: z.string(),
});

// Single group in confirm request
export const workOrderGroupConfirmItemSchema = z.object({
  groupKey: z.string(),
  name: z.string().min(1).max(200),
  originalRequirement: z.string().min(1),
  background: z.string().nullable().optional(),
  aiReviewGoal: z.string().nullable().optional(),
  userBusinessVersion: z.string().nullable().optional(),
  storyIds: z.array(z.string().uuid()).min(1),
});

// Confirm request
export const workOrderGroupingConfirmRequestSchema = z.object({
  requestId: z.string().uuid(),
  expectedSourceFingerprint: z.string(),
  groups: z.array(workOrderGroupConfirmItemSchema).min(1),
});

// Single group → WorkOrder mapping in confirm response
export const workOrderGroupMappingSchema = z.object({
  groupKey: z.string(),
  workOrderId: z.string().uuid(),
  name: z.string(),
  status: z.string(),
  storyIds: z.array(z.string().uuid()),
  storyTitles: z.array(z.string()),
  storyNumbers: z.array(z.number().int()),
});

// Confirm response
export const workOrderGroupingConfirmSchema = z.object({
  requestId: z.string().uuid(),
  createdWorkOrders: z.array(workOrderGroupMappingSchema),
  snapshotCount: z.number().int(),
  isReplay: z.boolean(),
});

// Story snapshot
export const workOrderStorySnapshotSchema = z.object({
  id: z.string().uuid(),
  workOrderId: z.string().uuid(),
  storyId: z.string().uuid(),
  storyVersionId: z.string().uuid(),
  storyNumber: z.number().int(),
  snapshotSchemaVersion: z.number().int(),
  title: z.string(),
  versionNumber: z.number().int(),
  snapshotChecksum: z.string(),
  containsAssumptions: z.boolean(),
  sourceRefCount: z.number().int(),
  createdAt: z.string().nullable(),
});

// ── Inferred Types ──

export type StoryGroupingSummary = z.infer<typeof storyGroupingSummarySchema>;
export type WorkOrderGroupPreview = z.infer<typeof workOrderGroupPreviewSchema>;
export type WorkOrderGroupingPreview = z.infer<typeof workOrderGroupingPreviewSchema>;
export type WorkOrderGroupConfirmItem = z.infer<typeof workOrderGroupConfirmItemSchema>;
export type WorkOrderGroupingConfirmRequest = z.infer<typeof workOrderGroupingConfirmRequestSchema>;
export type WorkOrderGroupMapping = z.infer<typeof workOrderGroupMappingSchema>;
export type WorkOrderGroupingConfirm = z.infer<typeof workOrderGroupingConfirmSchema>;
export type WorkOrderStorySnapshot = z.infer<typeof workOrderStorySnapshotSchema>;

// ── Error Codes ──

export type GroupingErrorCode =
  | 'TEMPORARY_SESSION'
  | 'SESSION_NOT_FOUND'
  | 'INELIGIBLE_STORIES'
  | 'STALE_PREVIEW'
  | 'REQUEST_CONFLICT'
  | 'STORY_ALREADY_USED'
  | 'NETWORK_ERROR'
  | 'UNEXPECTED_ERROR';

export class GroupingApiError extends Error {
  constructor(
    public readonly code: GroupingErrorCode,
    message: string,
  ) {
    super(message);
    this.name = 'GroupingApiError';
  }
}

const ERROR_MESSAGES: Record<GroupingErrorCode, string> = {
  TEMPORARY_SESSION: '当前为临时会话，需先转为项目会话才能创建 WorkOrder',
  SESSION_NOT_FOUND: '会话不存在或已被删除',
  INELIGIBLE_STORIES: '所选 Story 不符合创建条件',
  STALE_PREVIEW: 'Story 版本已变化，请重新预览',
  REQUEST_CONFLICT: '请求异常，请关闭后重试',
  STORY_ALREADY_USED: '所选 Story 已被用于其他 WorkOrder',
  NETWORK_ERROR: '网络异常，请检查连接后重试',
  UNEXPECTED_ERROR: '服务器异常，请稍后重试',
};

export function getGroupingErrorMessage(code: GroupingErrorCode): string {
  return ERROR_MESSAGES[code];
}
