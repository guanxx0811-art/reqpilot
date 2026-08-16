import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchWorkOrders,
  fetchWorkOrder,
  createWorkOrder,
  saveDocumentPreparation,
  startAIReview,
  listAIReviews,
  getAIReviewDetail,
  updateAIResults,
  submitForHumanReview,
  fetchReviewDetail,
  saveReviewDecisions,
  completeReview,
  retryRegistration,
  fetchRegistrationResult,
} from './api';
import type {
  CreateWorkOrderInput,
  DocumentPreparationUpdate,
} from './schemas';

const workOrdersKey = (projectId: string) => ['workOrders', projectId] as const;
const workOrderKey = (projectId: string, woId: string) => ['workOrder', projectId, woId] as const;
const aiReviewsKey = (projectId: string, woId: string) =>
  ['aiReviews', projectId, woId] as const;
const aiReviewDetailKey = (projectId: string, woId: string, rrId: string) =>
  ['aiReviewDetail', projectId, woId, rrId] as const;

export function useWorkOrders(projectId: string | undefined) {
  return useQuery({
    queryKey: workOrdersKey(projectId!),
    queryFn: () => fetchWorkOrders(projectId!),
    enabled: !!projectId,
    staleTime: 15_000,
  });
}

export function useWorkOrder(projectId: string | undefined, woId: string | undefined) {
  return useQuery({
    queryKey: workOrderKey(projectId!, woId!),
    queryFn: () => fetchWorkOrder(projectId!, woId!),
    enabled: !!projectId && !!woId,
  });
}

export function useCreateWorkOrder(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateWorkOrderInput) => createWorkOrder(projectId, input),
    onSuccess: () => qc.invalidateQueries({ queryKey: workOrdersKey(projectId) }),
  });
}

export function useSaveDocumentPreparation(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ fields, concurrency }: {
      fields: DocumentPreparationUpdate;
      concurrency?: { expected_row_version?: number; lock_token?: string; request_id?: string };
    }) => saveDocumentPreparation(projectId, woId, fields, concurrency),
    onSuccess: (wo) => {
      qc.setQueryData(workOrderKey(projectId, woId), wo);
      qc.invalidateQueries({ queryKey: workOrdersKey(projectId) });
    },
  });
}

export function useStartAIReview(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => startAIReview(projectId, woId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workOrderKey(projectId, woId) });
      qc.invalidateQueries({ queryKey: aiReviewsKey(projectId, woId) });
    },
  });
}

export function useAIReviews(projectId: string | undefined, woId: string | undefined) {
  return useQuery({
    queryKey: aiReviewsKey(projectId!, woId!),
    queryFn: () => listAIReviews(projectId!, woId!),
    enabled: !!projectId && !!woId,
    refetchInterval: (query) => {
      const reviews = query.state.data;
      if (!reviews || reviews.length === 0) return false;
      const hasRunning = reviews.some(
        (r) => r.workflow_status === 'queued' || r.workflow_status === 'running',
      );
      return hasRunning ? 3000 : false;
    },
  });
}

export function useAIReviewDetail(
  projectId: string | undefined,
  woId: string | undefined,
  rrId: string | undefined,
) {
  return useQuery({
    queryKey: aiReviewDetailKey(projectId!, woId!, rrId!),
    queryFn: () => getAIReviewDetail(projectId!, woId!, rrId!),
    enabled: !!projectId && !!woId && !!rrId,
  });
}

export function useUpdateAIResults(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      reviewRunId, requirements, concurrency,
    }: {
      reviewRunId: string; requirements: unknown[];
      concurrency?: { expected_row_version?: number; lock_token?: string };
    }) => updateAIResults(projectId, woId, reviewRunId, requirements, concurrency),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: aiReviewsKey(projectId, woId) });
    },
  });
}

export function useSubmitForHumanReview(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => submitForHumanReview(projectId, woId),
    onSuccess: (wo) => {
      qc.setQueryData(workOrderKey(projectId, woId), wo);
      qc.invalidateQueries({ queryKey: workOrdersKey(projectId) });
      qc.invalidateQueries({ queryKey: ['workOrderLifecycle', projectId] });
    },
  });
}

// ── Phase 10A-3: Human Review Hooks ──
const reviewDetailKey = (projectId: string, woId: string) =>
  ['reviewDetail', projectId, woId] as const;
const registrationResultKey = (projectId: string, woId: string) =>
  ['registrationResult', projectId, woId] as const;

export function useReviewDetail(projectId: string | undefined, woId: string | undefined) {
  return useQuery({
    queryKey: reviewDetailKey(projectId!, woId!),
    queryFn: () => fetchReviewDetail(projectId!, woId!),
    enabled: !!projectId && !!woId,
  });
}

export function useSaveReviewDecisions(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ request, concurrency }: {
      request: Parameters<typeof saveReviewDecisions>[2];
      concurrency?: { expected_row_version?: number; lock_token?: string };
    }) => saveReviewDecisions(projectId, woId, request, concurrency),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: reviewDetailKey(projectId, woId) });
      qc.invalidateQueries({ queryKey: workOrderKey(projectId, woId) });
      qc.invalidateQueries({ queryKey: workOrdersKey(projectId) });
      // Sync lifecycle row_version so next save uses updated value.
      qc.invalidateQueries({ queryKey: ['workOrderLifecycle', projectId] });
    },
  });
}

export function useCompleteReview(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => completeReview(projectId, woId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workOrderKey(projectId, woId) });
      qc.invalidateQueries({ queryKey: workOrdersKey(projectId) });
      qc.invalidateQueries({ queryKey: registrationResultKey(projectId, woId) });
      qc.invalidateQueries({ queryKey: reviewDetailKey(projectId, woId) });
    },
  });
}

export function useRetryRegistration(projectId: string, woId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => retryRegistration(projectId, woId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: workOrderKey(projectId, woId) });
      qc.invalidateQueries({ queryKey: registrationResultKey(projectId, woId) });
    },
  });
}

export function useRegistrationResult(projectId: string | undefined, woId: string | undefined) {
  return useQuery({
    queryKey: registrationResultKey(projectId!, woId!),
    queryFn: () => fetchRegistrationResult(projectId!, woId!),
    enabled: !!projectId && !!woId,
  });
}
