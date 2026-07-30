import { apiClient } from '@/api/client';
import { reviewRunSummarySchema } from './schemas';
import type { ReviewRunSummary } from './schemas';

export async function fetchReviewRuns(projectId: string): Promise<ReviewRunSummary[]> {
  const raw = await apiClient.get<unknown[]>(`/projects/${projectId}/review-runs`);
  return raw.map((item) => reviewRunSummarySchema.parse(item));
}
