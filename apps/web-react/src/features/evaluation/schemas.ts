import { z } from 'zod';

export const evalMetricSetSchema = z.object({
  all_correct_rate: z.number(),
  avg_citation_completeness: z.number(),
  avg_field_completeness: z.number(),
  category_match_rate: z.number(),
  human_decision_match_rate: z.number(),
  schema_valid_rate: z.number(),
});

export const evalConfigurationSchema = z.object({
  model_role: z.string(),
  prompt_version: z.string(),
  evidence_max_items: z.number().int(),
  evidence_max_chars: z.number().int(),
  successful_cases: z.number().int(),
  failed_cases: z.number().int(),
  latency_total_ms: z.number(),
  aggregate_metrics: evalMetricSetSchema,
});

export const evalCaseResultSchema = z.object({
  case_id: z.string(),
  schema_valid: z.boolean(),
  citation_completeness: z.number(),
  category_match: z.boolean(),
  required_field_completeness: z.number(),
  human_decision_match: z.boolean().nullable(),
  all_correct: z.boolean(),
  prediction_source: z.string(),
});

export const evaluationBaselineSchema = z.object({
  report_version: z.string().optional(),
  dataset_version: z.string(),
  generated_at: z.string(),
  total_cases: z.number().int(),
  executed_cases: z.number().int(),
  failed_cases: z.number().int(),
  real_model_used: z.boolean(),
  token_usage_available: z.boolean(),
  token_usage_note: z.string().nullable().optional(),
  recommendation: z.string().nullable().optional(),
  aggregate_metrics: evalMetricSetSchema,
  configurations: z.array(evalConfigurationSchema),
  per_case_results: z.array(evalCaseResultSchema),
  errors: z.array(z.unknown()).optional(),
});

export type EvaluationBaseline = z.infer<typeof evaluationBaselineSchema>;
export type EvalMetricSet = z.infer<typeof evalMetricSetSchema>;
export type EvalConfiguration = z.infer<typeof evalConfigurationSchema>;
export type EvalCaseResult = z.infer<typeof evalCaseResultSchema>;
