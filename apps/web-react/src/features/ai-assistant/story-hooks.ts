import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useStoryApi } from './story-context';
import type { StoryEditInput } from './api/story-interface';

// ── Query Keys ──

const SESSIONS_ROOT = ['assistantSessions'] as const;

const readinessKey = (sessionId: string) =>
  ['storyReadiness', sessionId] as const;
export { readinessKey };
const batchesKey = (sessionId: string) =>
  ['storyBatches', sessionId] as const;
const storiesListKey = (sessionId: string) =>
  ['stories', sessionId] as const;
const storyKey = (storyId: string) => ['story', storyId] as const;
const versionsKey = (storyId: string) =>
  ['storyVersions', storyId] as const;
const versionKey = (storyId: string, versionId: string) =>
  ['storyVersion', storyId, versionId] as const;

// ── Query Hooks ──

export function useReadiness(sessionId: string | undefined) {
  const api = useStoryApi();
  return useQuery({
    queryKey: readinessKey(sessionId!),
    queryFn: () => api.getGenerationReadiness(sessionId!),
    enabled: !!sessionId,
    staleTime: 15_000,
  });
}

export function useGenerationBatches(sessionId: string | undefined) {
  const api = useStoryApi();
  return useQuery({
    queryKey: batchesKey(sessionId!),
    queryFn: () => api.listGenerationBatches(sessionId!),
    enabled: !!sessionId,
  });
}

export function useStories(sessionId: string | undefined) {
  const api = useStoryApi();
  return useQuery({
    queryKey: storiesListKey(sessionId!),
    queryFn: () => api.listStories(sessionId!),
    enabled: !!sessionId,
  });
}

export function useStory(storyId: string | undefined) {
  const api = useStoryApi();
  return useQuery({
    queryKey: storyKey(storyId!),
    queryFn: () => api.getStory(storyId!),
    enabled: !!storyId,
    staleTime: 30_000,
  });
}

export function useStoryVersions(storyId: string | undefined) {
  const api = useStoryApi();
  return useQuery({
    queryKey: versionsKey(storyId!),
    queryFn: () => api.listStoryVersions(storyId!),
    enabled: !!storyId,
  });
}

export function useStoryVersion(
  storyId: string | undefined,
  versionId: string | undefined,
) {
  const api = useStoryApi();
  return useQuery({
    queryKey: versionKey(storyId!, versionId!),
    queryFn: () => api.getStoryVersion(storyId!, versionId!),
    enabled: !!storyId && !!versionId,
  });
}

// ── Mutation Hooks ──

export function useGenerateStories() {
  const api = useStoryApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      acknowledgePartial,
    }: {
      sessionId: string;
      acknowledgePartial?: boolean;
    }) => api.generateStories(sessionId, { acknowledgePartial }),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: storiesListKey(sessionId) });
      qc.invalidateQueries({ queryKey: batchesKey(sessionId) });
      qc.invalidateQueries({ queryKey: readinessKey(sessionId) });
    },
  });
}

export function useConfirmStory() {
  const api = useStoryApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      storyId,
      expectedRowVersion,
    }: {
      storyId: string;
      expectedRowVersion: number;
    }) => api.confirmStory(storyId, expectedRowVersion),
    onSuccess: (_data, { storyId }) => {
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
      // Also invalidate the story list so the sidebar reflects the new status
      qc.invalidateQueries({ queryKey: ['stories'] });
    },
  });
}

export function useDiscardStory() {
  const api = useStoryApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      storyId,
      expectedRowVersion,
    }: {
      storyId: string;
      expectedRowVersion: number;
    }) => api.discardStory(storyId, expectedRowVersion),
    onSuccess: (_data, { storyId }) => {
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
    },
  });
}

export function useAdoptStoryVersion() {
  const api = useStoryApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      storyId,
      versionId,
      expectedRowVersion,
    }: {
      storyId: string;
      versionId: string;
      expectedRowVersion: number;
    }) => api.adoptStoryVersion(storyId, versionId, expectedRowVersion),
    onSuccess: (_data, { storyId }) => {
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
      qc.invalidateQueries({ queryKey: versionsKey(storyId) });
    },
  });
}

export function useEditStory() {
  const api = useStoryApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      storyId,
      data,
      expectedRowVersion,
    }: {
      storyId: string;
      data: StoryEditInput;
      expectedRowVersion: number;
    }) => api.editStory(storyId, data, expectedRowVersion),
    onSuccess: (_data, { storyId }) => {
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
      qc.invalidateQueries({ queryKey: versionsKey(storyId) });
    },
  });
}
