import { apiClient } from '@/api/client';
import { requirementSummarySchema, requirementDetailSchema } from './schemas';
import type { RequirementSummary, RequirementDetail } from './schemas';

export async function fetchRequirements(
  projectId: string,
  params?: { requirement_type?: string; status?: string; limit?: number; offset?: number },
): Promise<RequirementSummary[]> {
  const searchParams = new URLSearchParams();
  if (params?.requirement_type) searchParams.set('requirement_type', params.requirement_type);
  if (params?.status) searchParams.set('status', params.status);
  if (params?.limit) searchParams.set('limit', String(params.limit));
  if (params?.offset) searchParams.set('offset', String(params.offset));
  const qs = searchParams.toString();
  const path = `/projects/${projectId}/requirements${qs ? `?${qs}` : ''}`;
  const raw = await apiClient.get<unknown[]>(path);
  return raw.map((item) => requirementSummarySchema.parse(item));
}

export async function fetchRequirementDetail(
  projectId: string,
  requirementId: string,
): Promise<RequirementDetail> {
  const raw = await apiClient.get<unknown>(`/projects/${projectId}/requirements/${requirementId}`);
  return requirementDetailSchema.parse(raw);
}
