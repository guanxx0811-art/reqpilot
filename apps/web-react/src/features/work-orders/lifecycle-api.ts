import { apiClient } from '@/api/client';
import {
  lifecycleDetailSchema,
  previousVersionRefSchema,
  editLockResponseSchema,
  heartbeatResponseSchema,
} from './lifecycle-schemas';
import type {
  LifecycleDetail,
  PreviousVersionRef,
  EditLockResponse,
  HeartbeatResponse,
  EditLockStatus,
} from './lifecycle-schemas';

// ── Lifecycle ──
export async function fetchWorkOrderLifecycle(
  projectId: string,
  workOrderId: string,
  clientSessionId?: string,
): Promise<LifecycleDetail> {
  const qs = clientSessionId ? `?client_session_id=${encodeURIComponent(clientSessionId)}` : '';
  const raw = await apiClient.get<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/lifecycle${qs}`,
  );
  return lifecycleDetailSchema.parse(raw);
}

export async function fetchPreviousVersionReference(
  projectId: string,
  workOrderId: string,
): Promise<PreviousVersionRef | null> {
  try {
    const raw = await apiClient.get<unknown>(
      `/projects/${projectId}/work-orders/${workOrderId}/previous-version-reference`,
    );
    return previousVersionRefSchema.parse(raw);
  } catch {
    return null;
  }
}

// ── Re-review ──
import { workOrderSchema } from './schemas';
import type { WorkOrder } from './schemas';

export async function reReviewWorkOrder(
  projectId: string,
  workOrderId: string,
): Promise<WorkOrder> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/re-review`,
  );
  return workOrderSchema.parse(raw);
}

// ── Void ──
export async function voidWorkOrder(
  projectId: string,
  workOrderId: string,
): Promise<void> {
  await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/void`,
  );
}

// ── Cancellation Status ──
export async function fetchCancellationStatus(
  projectId: string,
  workOrderId: string,
): Promise<unknown> {
  return apiClient.get<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/cancellation-status`,
  );
}

// ── Edit Lock ──
export async function acquireEditLock(
  projectId: string,
  workOrderId: string,
  clientSessionId: string,
): Promise<EditLockResponse> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/edit-lock?client_session_id=${encodeURIComponent(clientSessionId)}`,
  );
  return editLockResponseSchema.parse(raw);
}

export async function getEditLock(
  projectId: string,
  workOrderId: string,
  clientSessionId: string,
): Promise<EditLockStatus> {
  // Returns same structure as lifecycle.edit_lock embedded
  const raw = await apiClient.get<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/edit-lock?client_session_id=${encodeURIComponent(clientSessionId)}`,
  );
  return raw as EditLockStatus;
}

// For heartbeat and release, we send lock_token and client_session_id as query params
// The backend uses EditLockHeartbeatQuery / EditLockReleaseQuery
export async function heartbeatEditLock(
  projectId: string,
  workOrderId: string,
  clientSessionId: string,
  lockToken: string,
): Promise<HeartbeatResponse> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/work-orders/${workOrderId}/edit-lock/heartbeat?client_session_id=${encodeURIComponent(clientSessionId)}&lock_token=${encodeURIComponent(lockToken)}`,
  );
  return heartbeatResponseSchema.parse(raw);
}

export async function releaseEditLock(
  projectId: string,
  workOrderId: string,
  clientSessionId: string,
  lockToken: string,
): Promise<void> {
  // DELETE with query params — use fetch directly
  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api';
  const url = `${baseUrl}/projects/${projectId}/work-orders/${workOrderId}/edit-lock?client_session_id=${encodeURIComponent(clientSessionId)}&lock_token=${encodeURIComponent(lockToken)}`;
  const response = await fetch(url, { method: 'DELETE' });
  if (!response.ok && response.status !== 200) {
    throw new Error(`释放编辑锁失败（${response.status}）`);
  }
}
