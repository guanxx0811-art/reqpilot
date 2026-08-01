import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useRefinementApi } from './refinement-context';
import type { StoryRefineInput } from './api/refinement-interface';

const versionsKey = (storyId: string) =>
  ['storyVersions', storyId] as const;
const storyKey = (storyId: string) => ['story', storyId] as const;

export function useRefineStory() {
  const api = useRefinementApi();
  const qc = useQueryClient();

  return useMutation({
    mutationFn: ({
      storyId,
      data,
    }: {
      storyId: string;
      data: StoryRefineInput;
    }) => api.refineStory(storyId, data),
    onSuccess: (_data, { storyId }) => {
      qc.invalidateQueries({ queryKey: versionsKey(storyId) });
      qc.invalidateQueries({ queryKey: storyKey(storyId) });
    },
  });
}
