import { z } from 'zod';

// ── Source Reference ──

export const sourceRefTypeSchema = z.enum([
  'user_message',
  'project_document',
  'requirement_version',
  'ai_inference',
]);

export const sourceReferenceViewSchema = z.object({
  type: sourceRefTypeSchema,
  reference: z.string(),
  label: z.string(),
  available: z.boolean(),
});
export type SourceReferenceView = z.infer<typeof sourceReferenceViewSchema>;

// ── Session ──

export const sessionModeSchema = z.enum(['temporary', 'project']);
export const sessionStatusSchema = z.enum(['active', 'archived']);

export const assistantSessionViewSchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  mode: sessionModeSchema,
  projectId: z.string().uuid().nullable(),
  projectName: z.string().nullable(),
  status: sessionStatusSchema,
  messageCount: z.number().int().nullable(),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type AssistantSessionView = z.infer<typeof assistantSessionViewSchema>;

// ── Message ──

export const messageRoleSchema = z.enum(['user', 'assistant', 'system']);
export const messageStatusSchema = z.enum(['complete', 'failed', 'cancelled']);
export const structuredExtractionStatusSchema = z.enum([
  'not_applicable',
  'succeeded',
  'failed',
]);

export const assistantMessageViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  role: messageRoleSchema,
  content: z.string(),
  status: messageStatusSchema,
  structuredExtractionStatus: structuredExtractionStatusSchema.nullable(),
  turnContextNote: z.string().nullable(),
  createdAt: z.string(),
});
export type AssistantMessageView = z.infer<typeof assistantMessageViewSchema>;

// ── Conclusion ──

export const conclusionCategorySchema = z.enum([
  'user_role',
  'user_goal',
  'business_value',
  'scenario',
  'in_scope',
  'out_of_scope',
  'business_rule',
  'exception_path',
  'constraint',
  'dependency',
  'risk',
  'assumption',
  'clarification_question',
  'discussion_conclusion',
  'story_readiness',
]);
export type ConclusionCategory = z.infer<typeof conclusionCategorySchema>;

export const conclusionItemStatusSchema = z.enum([
  'confirmed',
  'ai_suggested',
  'needs_clarification',
]);
export type ConclusionItemStatus = z.infer<typeof conclusionItemStatusSchema>;

export const proposedChangeSchema = z.object({
  id: z.string().uuid(),
  proposedContent: z.string(),
  proposedStatus: conclusionItemStatusSchema,
  reason: z.string().nullable(),
});

export const conclusionItemViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  category: conclusionCategorySchema,
  content: z.string(),
  status: conclusionItemStatusSchema,
  rowVersion: z.number().int(),
  proposedChange: proposedChangeSchema.nullable(),
  sourceRefs: z.array(sourceReferenceViewSchema),
  createdAt: z.string(),
  updatedAt: z.string(),
});
export type ConclusionItemView = z.infer<typeof conclusionItemViewSchema>;

// ── Revision ──

export const revisionSourceSchema = z.enum([
  'ai_delta',
  'user_edit',
  'user_confirm',
  'ai_proposal',
]);

export const conclusionRevisionViewSchema = z.object({
  id: z.string().uuid(),
  conclusionItemId: z.string().uuid(),
  previousContent: z.string(),
  previousStatus: conclusionItemStatusSchema,
  newContent: z.string().nullable(),
  newStatus: conclusionItemStatusSchema.nullable(),
  source: revisionSourceSchema,
  createdAt: z.string(),
});
export type ConclusionRevisionView = z.infer<typeof conclusionRevisionViewSchema>;

// ── Context Selection ──

export const contextTypeSchema = z.enum(['document_version', 'requirement_version']);

export const contextSelectionViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  contextType: contextTypeSchema,
  resourceId: z.string(),
  resourceLabel: z.string(),
  isDefault: z.boolean(),
  isTempAdded: z.boolean(),
  isTempExcluded: z.boolean(),
  available: z.boolean(),
});
export type ContextSelectionView = z.infer<typeof contextSelectionViewSchema>;

// ── Turn ──

export const turnStatusSchema = z.enum(['running', 'completed', 'failed', 'cancelled']);

export const brainstormTurnViewSchema = z.object({
  id: z.string().uuid(),
  sessionId: z.string().uuid(),
  userMessage: assistantMessageViewSchema,
  assistantMessage: assistantMessageViewSchema.nullable(),
  conclusionDeltaIds: z.array(z.string().uuid()),
  status: turnStatusSchema,
  createdAt: z.string(),
});
export type BrainstormTurnView = z.infer<typeof brainstormTurnViewSchema>;

// ── API Error ──

export const semanticErrorCodeSchema = z.enum([
  'SESSION_NOT_FOUND',
  'SESSION_ARCHIVED',
  'SESSION_PROJECT_MISMATCH',
  'TEMPORARY_SESSION_CONTEXT_FORBIDDEN',
  'CONTEXT_RESOURCE_NOT_FOUND',
  'CONTEXT_RESOURCE_PROJECT_MISMATCH',
  'CONTEXT_ALREADY_SELECTED',
  'BRAINSTORM_RUN_ALREADY_ACTIVE',
  'STRUCTURED_OUTPUT_INVALID',
  'CONCLUSION_NOT_FOUND',
  'CONCLUSION_ROW_VERSION_CONFLICT',
  'REVISION_ALREADY_RESOLVED',
  'PROJECT_ACCESS_DENIED',
]);
export type SemanticErrorCode = z.infer<typeof semanticErrorCodeSchema>;
