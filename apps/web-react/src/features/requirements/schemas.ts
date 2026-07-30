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

export const requirementDetailSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  origin_key: z.string(),
  status: z.string(),
  current_version: z.number().int(),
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
});

export type RequirementSummary = z.infer<typeof requirementSummarySchema>;
export type RequirementDetail = z.infer<typeof requirementDetailSchema>;
export type EvidenceSummary = z.infer<typeof evidenceSummarySchema>;
