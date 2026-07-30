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
