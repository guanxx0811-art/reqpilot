import { apiClient } from '@/api/client';
import {
  workOrderFamilyGroupSchema,
  workOrderSchema,
  startAIReviewResponseSchema,
  aiReviewListItemSchema,
  aiReviewDetailSchema,
  documentVersionSimpleSchema,
} from './schemas';
import type {
  WorkOrder,
  WorkOrderFamilyGroup,
  CreateWorkOrderInput,
  DocumentPreparationUpdate,
  StartAIReviewResponse,
  AIReviewListItem,
  AIReviewDetail,
  DocumentVersionSimple,
} from './schemas';

export async function fetchWorkOrders(projectId: string): Promise<WorkOrderFamilyGroup[]> {
  const raw = await apiClient.get<unknown[]>(`/projects/${projectId}/work-orders`);
  return raw.map((item) => workOrderFamilyGroupSchema.parse(item));
}

export async function fetchWorkOrder(
  projectId: string,
  workOrderId: string,
): Promise<WorkOrder> {
  const raw = await apiClient.get<unknown>(`/projects/${projectId}/work-orders/${workOrderId}`);
  return workOrderSchema.parse(raw);
}

export async function createWorkOrder(
  projectId: string,
  input: CreateWorkOrderInput,
): Promise<WorkOrder> {
  const raw = await apiClient.post<unknown>(`/projects/${projectId}/work-orders`, input);
  return workOrderSchema.parse(raw);
}

export async function saveDocumentPreparation(
  projectId: string,
  workOrderId: string,
  fields: DocumentPreparationUpdate,
  concurrency?: { expected_row_version?: number; lock_token?: string; request_id?: string },
): Promise<WorkOrder> {
  const body: Record<string, unknown> = { ...fields };
  if (concurrency?.expected_row_version != null) body.expected_row_version = concurrency.expected_row_version;
  if (concurrency?.lock_token) body.lock_token = concurrency.lock_token;
  if (concurrency?.request_id) body.request_id = concurrency.request_id;
  const raw = await apiClient.patch<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}`,
    body,
  );
  return workOrderSchema.parse(raw);
}

export async function getDocumentVersions(
  projectId: string,
  workOrderId: string,
): Promise<DocumentVersionSimple[]> {
  const raw = await apiClient.get<unknown[]>(
    `/projects/${projectId}/work-orders/${workOrderId}/document-versions`,
  );
  return raw.map((item) => documentVersionSimpleSchema.parse(item));
}

export async function startAIReview(
  projectId: string,
  workOrderId: string,
): Promise<StartAIReviewResponse> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/ai-reviews`,
  );
  return startAIReviewResponseSchema.parse(raw);
}

export async function listAIReviews(
  projectId: string,
  workOrderId: string,
): Promise<AIReviewListItem[]> {
  const raw = await apiClient.get<unknown[]>(
    `/projects/${projectId}/work-orders/${workOrderId}/ai-reviews`,
  );
  return raw.map((item) => aiReviewListItemSchema.parse(item));
}

export async function getAIReviewDetail(
  projectId: string,
  workOrderId: string,
  reviewRunId: string,
): Promise<AIReviewDetail> {
  const raw = await apiClient.get<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/ai-reviews/${reviewRunId}`,
  );
  return aiReviewDetailSchema.parse(raw);
}

export async function updateAIResults(
  projectId: string,
  workOrderId: string,
  reviewRunId: string,
  requirements: unknown[],
  concurrency?: { expected_row_version?: number; lock_token?: string },
): Promise<{ status: string; row_version: string }> {
  const body: Record<string, unknown> = { requirements };
  if (concurrency?.expected_row_version != null) body.expected_row_version = concurrency.expected_row_version;
  if (concurrency?.lock_token) body.lock_token = concurrency.lock_token;
  const raw = await apiClient.patch<Record<string, unknown>>(
    `/projects/${projectId}/work-orders/${workOrderId}/ai-reviews/${reviewRunId}/results`,
    body,
  );
  return { status: String(raw.status || 'ok'), row_version: String(raw.row_version || '0') };
}

export async function submitForHumanReview(
  projectId: string,
  workOrderId: string,
): Promise<WorkOrder> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/submit-human-review`,
  );
  return workOrderSchema.parse(raw);
}

// ── Phase 10A-3: Human Review ──
import {
  reviewDetailSchema,
  submitDecisionsResponseSchema,
  registrationResultSchema,
  registrationSummarySchema,
} from './schemas';
import type {
  ReviewDetail,
  SubmitDecisionsRequest,
  SubmitDecisionsResponse,
  RegistrationResult,
  RegistrationSummary,
} from './schemas';

export async function fetchReviewDetail(
  projectId: string,
  workOrderId: string,
): Promise<ReviewDetail> {
  const raw = await apiClient.get<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/review-detail`,
  );
  return reviewDetailSchema.parse(raw);
}

export async function saveReviewDecisions(
  projectId: string,
  workOrderId: string,
  request: SubmitDecisionsRequest,
  concurrency?: { expected_row_version?: number; lock_token?: string },
): Promise<SubmitDecisionsResponse> {
  const body: Record<string, unknown> = { ...request };
  if (concurrency?.expected_row_version != null) body.expected_row_version = concurrency.expected_row_version;
  if (concurrency?.lock_token) body.lock_token = concurrency.lock_token;
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/review-decisions`,
    body,
  );
  return submitDecisionsResponseSchema.parse(raw);
}

export async function completeReview(
  projectId: string,
  workOrderId: string,
): Promise<RegistrationResult> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/complete-review`,
  );
  return registrationResultSchema.parse(raw);
}

export async function retryRegistration(
  projectId: string,
  workOrderId: string,
): Promise<RegistrationResult> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/retry-registration`,
  );
  return registrationResultSchema.parse(raw);
}

export async function fetchRegistrationResult(
  projectId: string,
  workOrderId: string,
): Promise<RegistrationSummary> {
  const raw = await apiClient.get<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/registration-result`,
  );
  return registrationSummarySchema.parse(raw);
}
