import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchProjectOverviews, createProject } from './api';
import type { CreateProjectInput } from './schemas';

const PROJECT_OVERVIEWS_KEY = ['projects', 'overviews'] as const;

export function useProjectOverviews() {
  return useQuery({
    queryKey: PROJECT_OVERVIEWS_KEY,
    queryFn: fetchProjectOverviews,
    staleTime: 30_000,
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: CreateProjectInput) => createProject(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PROJECT_OVERVIEWS_KEY });
    },
  });
}
