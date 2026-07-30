import { apiClient } from '@/api/client';
import { evaluationBaselineSchema } from './schemas';
import type { EvaluationBaseline } from './schemas';

export async function fetchEvaluationBaseline(): Promise<EvaluationBaseline> {
  const raw = await apiClient.get<unknown>('/evaluations/phase7/baseline');
  return evaluationBaselineSchema.parse(raw);
}
