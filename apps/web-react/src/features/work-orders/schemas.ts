import { z } from 'zod';

// ── WorkOrder ──
export const workOrderSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  family_id: z.string().uuid(),
  workflow_version: z.number().int(),
  name: z.string(),
  user_business_version: z.string().nullable(),
  phase: z.string(),
  status: z.string(),
  original_requirement: z.string(),
  background: z.string().nullable(),
  ai_review_goal: z.string().nullable(),
  source_work_order_id: z.string().uuid().nullable(),
  current_review_run_id: z.string().uuid().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const workOrderFamilyGroupSchema = z.object({
  family_id: z.string().uuid(),
  name: z.string(),
  user_business_version: z.string().nullable(),
  latest_workflow_version: z.number().int(),
  current_effective_version: z.number().int().nullable(),
  phase: z.string(),
  status: z.string(),
  updated_at: z.string(),
  versions: z.array(z.lazy(() => workOrderSchema)),
});

export const createWorkOrderSchema = z.object({
  name: z.string().min(1, '名称不能为空').max(200),
  original_requirement: z.string().min(1, '原始需求不能为空'),
  user_business_version: z.string().max(100).optional(),
  background: z.string().optional(),
  ai_review_goal: z.string().optional(),
});

// ── Document Preparation ──
export const documentVersionEntrySchema = z.object({
  document_id: z.string().uuid(),
  document_version_id: z.string().uuid(),
});

export const documentPreparationUpdateSchema = z.object({
  name: z.string().min(1).max(200).optional(),
  original_requirement: z.string().min(1).optional(),
  user_business_version: z.string().max(100).optional(),
  background: z.string().optional(),
  ai_review_goal: z.string().optional(),
  document_versions: z.array(documentVersionEntrySchema).optional(),
});

// ── AI Review ──
export const startAIReviewResponseSchema = z.object({
  review_run_id: z.string().uuid(),
  workflow_execution_id: z.string().uuid(),
  review_run_status: z.string(),
  workflow_status: z.string(),
  requirements_count: z.number().int(),
});

export const aiReviewListItemSchema = z.object({
  review_run_id: z.string().uuid(),
  status: z.string(),
  workflow_execution_id: z.string().uuid().nullable(),
  workflow_status: z.string().nullable(),
  review_goal: z.string().nullable(),
  created_at: z.string(),
  completed_at: z.string().nullable(),
  is_current: z.boolean(),
  requirements_count: z.number().int(),
});

export const evidenceItemSchema = z.object({
  evidence_id: z.string(),
  document_id: z.string(),
  document_version_id: z.string(),
  text_snippet: z.string(),
  reference: z.string(),
  relation: z.string(),
});

export const requirementResultSchema = z.object({
  requirement_id: z.string(),
  origin_key: z.string(),
  title: z.string(),
  description: z.string().nullable(),
  requirement_type: z.string(),
  user_role: z.string().nullable(),
  scenario: z.string().nullable(),
  expected_behavior: z.string().nullable(),
  business_rules: z.array(z.string()),
  acceptance_criteria: z.array(z.string()),
  risk_level: z.string(),
  confidence: z.number().nullable(),
  status: z.string(),
  evidence: z.array(evidenceItemSchema),
});

export const aiReviewDetailSchema = z.object({
  review_run_id: z.string().uuid(),
  status: z.string(),
  workflow_execution_id: z.string().uuid().nullable(),
  workflow_status: z.string().nullable(),
  review_goal: z.string().nullable(),
  created_at: z.string(),
  completed_at: z.string().nullable(),
  source_document_versions: z.array(
    z.object({
      document_id: z.string(),
      document_version_id: z.string(),
      ordinal: z.number(),
      filename: z.string().nullable(),
    }),
  ),
  requirements: z.array(requirementResultSchema),
});

// ── Document Version Simple ──
export const documentVersionSimpleSchema = z.object({
  document_id: z.string(),
  document_version_id: z.string(),
  filename: z.string().nullable().optional(),
  document_type: z.string().nullable().optional(),
  version_number: z.number().int().nullable().optional(),
});

// ── Phase 10A-3: Human Review ──

export const editedContentSchema = z.object({
  title: z.string().min(1, '标题不能为空'),
  description: z.string().nullable().optional(),
  requirement_type: z.string(),
  user_role: z.string().nullable().optional(),
  scenario: z.string().nullable().optional(),
  expected_behavior: z.string().nullable().optional(),
  business_rules: z.array(z.string()),
  acceptance_criteria: z.array(z.string()),
  risk_level: z.string(),
  confidence: z.number().nullable().optional(),
});
// Response includes internal round-trip fields
export const editedContentResponseSchema = editedContentSchema.extend({
  id: z.string().nullable().optional(),
  project_id: z.string().nullable().optional(),
  requirement_id: z.string().nullable().optional(),
  version_number: z.number().int().nullable().optional(),
  review_run_id: z.string().nullable().optional(),
});

export const reviewDecisionEntrySchema = z.object({
  requirement_id: z.string().uuid(),
  decision: z.enum(['confirmed', 'confirmed_after_edit', 'clarification_required', 'rejected']),
  edited_content: editedContentSchema.nullable().optional(),
  clarification_note: z.string().max(2000).nullable().optional(),
  rejection_reason: z.string().max(2000).nullable().optional(),
  registry_action: z
    .enum(['create_new', 'update_existing', 'no_longer_applicable'])
    .nullable()
    .optional(),
  target_requirement_id: z.string().uuid().nullable().optional(),
  comment: z.string().max(2000).nullable().optional(),
});

export const submitDecisionsRequestSchema = z.object({
  submission_id: z.string().uuid(),
  decisions: z.array(reviewDecisionEntrySchema).min(1),
  actor_id: z.string().max(128).nullable().optional(),
});

export const submitDecisionsResponseSchema = z.object({
  accepted_count: z.number().int(),
  idempotent: z.boolean(),
  work_order_status: z.string(),
  work_order_phase: z.string(),
});

export const aiCandidateItemSchema = z.object({
  requirement_id: z.string(),
  origin_key: z.string(),
  status: z.string(),
  title: z.string(),
  description: z.string().nullable(),
  requirement_type: z.string(),
});

export const savedDecisionItemSchema = z.object({
  requirement_id: z.string(),
  decision: z.string(),
  registry_action: z.string().nullable().optional(),
  target_requirement_id: z.string().nullable().optional(),
  clarification_note: z.string().nullable().optional(),
  rejection_reason: z.string().nullable().optional(),
  comment: z.string().nullable().optional(),
  edited_content: editedContentResponseSchema.nullable().optional(),
  decided_at: z.string().nullable().optional(),
});

export const reviewDetailSchema = z.object({
  phase: z.string(),
  status: z.string(),
  current_review_run_id: z.string().nullable(),
  ai_candidates: z.array(aiCandidateItemSchema),
  saved_decisions: z.array(savedDecisionItemSchema),
});

export const registrationResultSchema = z.object({
  confirmed_count: z.number().int(),
  confirmed_after_edit_count: z.number().int(),
  clarification_required_count: z.number().int(),
  rejected_count: z.number().int(),
  create_new_count: z.number().int(),
  update_existing_count: z.number().int(),
  no_longer_applicable_count: z.number().int(),
  failed_entries: z.array(z.record(z.string(), z.unknown())),
  work_order_status: z.string(),
  work_order_phase: z.string(),
});

export const registrationSummarySchema = z.object({
  phase: z.string(),
  status: z.string(),
  current_review_run_id: z.string().nullable(),
  counts: z.record(z.string(), z.number().int()),
});

export type WorkOrder = z.infer<typeof workOrderSchema>;
export type WorkOrderFamilyGroup = z.infer<typeof workOrderFamilyGroupSchema>;
export type CreateWorkOrderInput = z.infer<typeof createWorkOrderSchema>;
export type DocumentPreparationUpdate = z.infer<typeof documentPreparationUpdateSchema>;
export type StartAIReviewResponse = z.infer<typeof startAIReviewResponseSchema>;
export type AIReviewListItem = z.infer<typeof aiReviewListItemSchema>;
export type AIReviewDetail = z.infer<typeof aiReviewDetailSchema>;
export type RequirementResult = z.infer<typeof requirementResultSchema>;
export type EvidenceItem = z.infer<typeof evidenceItemSchema>;
export type DocumentVersionSimple = z.infer<typeof documentVersionSimpleSchema>;
export type EditedContent = z.infer<typeof editedContentSchema>;
export type ReviewDecisionEntry = z.infer<typeof reviewDecisionEntrySchema>;
export type SubmitDecisionsRequest = z.infer<typeof submitDecisionsRequestSchema>;
export type SubmitDecisionsResponse = z.infer<typeof submitDecisionsResponseSchema>;
export type AICandidateItem = z.infer<typeof aiCandidateItemSchema>;
export type SavedDecisionItem = z.infer<typeof savedDecisionItemSchema>;
export type ReviewDetail = z.infer<typeof reviewDetailSchema>;
export type RegistrationResult = z.infer<typeof registrationResultSchema>;
export type RegistrationSummary = z.infer<typeof registrationSummarySchema>;
