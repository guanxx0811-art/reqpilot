import { useQuery } from '@tanstack/react-query';
import { fetchReviewRuns } from './api';

export function useReviewRuns(projectId: string | undefined) {
  return useQuery({
    queryKey: ['reviewRuns', projectId],
    queryFn: () => fetchReviewRuns(projectId!),
    enabled: !!projectId,
    staleTime: 15_000,
  });
}
