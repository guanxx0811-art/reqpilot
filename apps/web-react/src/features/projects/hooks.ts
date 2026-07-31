import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchProjectOverviews, createProject, updateProject } from './api';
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

export function useUpdateProject() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, fields }: { id: string; fields: Partial<CreateProjectInput> }) =>
      updateProject(id, fields),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PROJECT_OVERVIEWS_KEY });
    },
  });
}
