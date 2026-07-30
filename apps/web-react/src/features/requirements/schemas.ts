import { z } from 'zod';

export const requirementSummarySchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  origin_key: z.string(),
  status: z.string(),
  requirement_type: z.string().nullable(),
  title: z.string().nullable(),
  risk_level: z.string().nullable(),
  current_version: z.number().int(),
  created_at: z.string().nullable(),
});

export const evidenceSummarySchema = z.object({
  evidence_id: z.string().uuid(),
  relation: z.string(),
  text_snippet: z.string(),
  reference: z.string(),
  chunk_index: z.number().int(),
});

export const sourceWorkOrderRefSchema = z.object({
  work_order_id: z.string(),
  workflow_version: z.number().int().nullable(),
  work_order_name: z.string().nullable(),
  work_order_status: z.string().nullable(),
});

export const requirementVersionSummarySchema = z.object({
  version_id: z.string(),
  requirement_id: z.string(),
  version_number: z.number().int(),
  title: z.string(),
  requirement_type: z.string().nullable(),
  status: z.string(),
  is_latest: z.boolean(),
  is_current_effective: z.boolean(),
  previous_version_id: z.string().nullable(),
  source_work_order: sourceWorkOrderRefSchema.nullable(),
  registry_action: z.string().nullable(),
  created_at: z.string().nullable(),
});

export const requirementVersionDetailSchema = z.object({
  version_id: z.string(),
  requirement_id: z.string(),
  version_number: z.number().int(),
  title: z.string(),
  description: z.string().nullable(),
  requirement_type: z.string().nullable(),
  user_role: z.string().nullable(),
  scenario: z.string().nullable(),
  expected_behavior: z.string().nullable(),
  business_rules: z.array(z.string()),
  acceptance_criteria: z.array(z.string()),
  risk_level: z.string().nullable(),
  confidence: z.number().nullable(),
  status: z.string(),
  is_latest: z.boolean(),
  is_current_effective: z.boolean(),
  previous_version_id: z.string().nullable(),
  source_work_order: sourceWorkOrderRefSchema.nullable(),
  registry_action: z.string().nullable(),
  created_at: z.string().nullable(),
});

export const requirementDetailSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  origin_key: z.string(),
  status: z.string(),
  current_version: z.number().int(),
  latest_version: z.number().int(),
  total_versions: z.number().int(),
  current_effective_version: z.number().int().nullable(),
  created_at: z.string().nullable(),
  title: z.string().nullable(),
  description: z.string().nullable(),
  requirement_type: z.string().nullable(),
  user_role: z.string().nullable(),
  scenario: z.string().nullable(),
  expected_behavior: z.string().nullable(),
  business_rules: z.array(z.string()),
  acceptance_criteria: z.array(z.string()),
  risk_level: z.string().nullable(),
  confidence: z.number().nullable(),
  evidence: z.array(evidenceSummarySchema),
  source_work_order: sourceWorkOrderRefSchema.nullable(),
});

export type RequirementSummary = z.infer<typeof requirementSummarySchema>;
export type RequirementDetail = z.infer<typeof requirementDetailSchema>;
export type EvidenceSummary = z.infer<typeof evidenceSummarySchema>;
export type SourceWorkOrderRef = z.infer<typeof sourceWorkOrderRefSchema>;
export type RequirementVersionSummary = z.infer<typeof requirementVersionSummarySchema>;
export type RequirementVersionDetail = z.infer<typeof requirementVersionDetailSchema>;
