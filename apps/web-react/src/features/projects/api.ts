import { apiClient } from '@/api/client';
import { projectOverviewSchema, projectSchema } from './schemas';
import type { ProjectOverview, ProjectInfo, CreateProjectInput } from './schemas';

export async function fetchProjectOverviews(): Promise<ProjectOverview[]> {
  const raw = await apiClient.get<unknown[]>('/projects/overview');
  return raw.map((item) => projectOverviewSchema.parse(item));
}

export async function fetchProjects(): Promise<ProjectInfo[]> {
  const raw = await apiClient.get<unknown[]>('/projects');
  return raw.map((item) => projectSchema.parse(item));
}

export async function fetchProject(id: string): Promise<ProjectInfo> {
  const raw = await apiClient.get<unknown>(`/projects/${id}`);
  return projectSchema.parse(raw);
}

export async function createProject(input: CreateProjectInput): Promise<ProjectInfo> {
  const body: Record<string, unknown> = {
    name: input.name,
    description: input.description,
    goal: input.goal,
  };
  if (input.status) body.status = input.status;
  if (input.tags && input.tags.length > 0) body.tags = input.tags;

  const raw = await apiClient.post<unknown>('/projects', body);
  return projectSchema.parse(raw);
}

export async function updateProject(
  id: string,
  fields: Partial<CreateProjectInput>,
): Promise<ProjectInfo> {
  const raw = await apiClient.patch<unknown>(`/projects/${id}`, fields);
  return projectSchema.parse(raw);
}
