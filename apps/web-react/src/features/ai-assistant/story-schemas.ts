import { z } from 'zod';

// ── Generation Readiness ──

export const readinessStatusSchema = z.enum(['ready', 'partial', 'insufficient']);

export const generationReadinessViewSchema = z.object({
  sessionId: z.string().uuid(),
  status: readinessStatusSchema,
  confirmedCount: z.number().int(),
  aiSuggestedCount: z.number().int(),
  clarificationCount: z.number().int(),
  blockingReasons: z.array(z.string()),
});
export type GenerationReadinessView = z.infer<typeof generationReadinessViewSchema>;

// ── Generation Batch ──

export const batchStatusSchema = z.enum(['pending', 'running', 'completed', 'failed']);

export const generationBatchViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  status: batchStatusSchema,
  storyCount: z.number().int(),
  createdAt: z.string(),
});
export type GenerationBatchView = z.infer<typeof generationBatchViewSchema>;

// ── Story Summary ──

export const storyStatusSchema = z.enum(['draft', 'confirmed', 'discarded']);

export const userStorySummaryViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  storyNumber: z.number().int(),
  title: z.string(),
  status: storyStatusSchema,
  adoptedVersionNumber: z.number().int().nullable(),
  containsAssumptions: z.boolean(),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type UserStorySummaryView = z.infer<typeof userStorySummaryViewSchema>;

// ── Story Detail ──

export const userStoryDetailViewSchema = userStorySummaryViewSchema.extend({
  adoptedVersionId: z.string().uuid().nullable(),
  rowVersion: z.number().int(),
});
export type UserStoryDetailView = z.infer<typeof userStoryDetailViewSchema>;

// ── Story Version ──

export const changeSourceSchema = z.enum([
  'ai_generated',
  'user_edit',
  'ai_refinement',
  'split',
  'merge',
]);

export const userStoryVersionViewSchema = z.object({
  id: z.string().uuid(),
  storyId: z.string().uuid(),
  versionNumber: z.number().int(),
  title: z.string(),
  userRole: z.string().nullable(),
  goal: z.string().nullable(),
  businessValue: z.string().nullable(),
  description: z.string().nullable(),
  acceptanceCriteria: z.array(z.string()),
  businessRules: z.array(z.string()),
  assumptions: z.array(z.string()),
  dependencies: z.array(z.string()),
  risks: z.array(z.string()),
  priority: z.string().nullable(),
  changeSource: changeSourceSchema,
  changeReason: z.string().nullable(),
  sourceBatchId: z.string().uuid().nullable(),
  isAdopted: z.boolean(),
  createdAt: z.string(),
});
export type UserStoryVersionView = z.infer<typeof userStoryVersionViewSchema>;

// ── Field Diff ──

export const changeTypeSchema = z.enum(['added', 'removed', 'changed']);

export const userStoryFieldDiffViewSchema = z.object({
  fieldName: z.string(),
  leftValue: z.string().nullable(),
  rightValue: z.string().nullable(),
  changeType: changeTypeSchema,
  leftIsAdopted: z.boolean(),
  rightIsAdopted: z.boolean(),
});
export type UserStoryFieldDiffView = z.infer<typeof userStoryFieldDiffViewSchema>;

// ── Source Reference ──

export const userStorySourceRefViewSchema = z.object({
  fieldName: z.string(),
  sourceType: z.enum([
    'user_message',
    'project_document',
    'requirement_version',
    'ai_inference',
  ]),
  displayLabel: z.string(),
  locator: z.string().nullable(),
  isInference: z.boolean(),
  available: z.boolean(),
});
export type UserStorySourceRefView = z.infer<typeof userStorySourceRefViewSchema>;

// ── Story Operation Error ──

export const storyErrorCodeSchema = z.enum([
  'SESSION_NOT_FOUND',
  'SESSION_NOT_READY',
  'SESSION_INSUFFICIENT',
  'GENERATION_ALREADY_ACTIVE',
  'STORY_NOT_FOUND',
  'STORY_DISCARDED',
  'STORY_ROW_VERSION_CONFLICT',
  'VERSION_NOT_FOUND',
  'VERSION_WRONG_STORY',
  'ALREADY_ADOPTED',
  'ADOPTED_VERSION_REQUIRED',
  'PROJECT_ACCESS_DENIED',
  'TEMPORARY_SESSION',
  'REFINEMENT_OUTPUT_INVALID',
  'BASE_VERSION_INVALID',
  'REFINEMENT_FAILED',
  'NETWORK_ERROR',
]);
export type StoryErrorCode = z.infer<typeof storyErrorCodeSchema>;
