import { useQuery } from '@tanstack/react-query';
import {
  fetchRequirements,
  fetchRequirementDetail,
  fetchRequirementVersions,
  fetchRequirementVersionDetail,
} from './api';

export function useRequirements(
  projectId: string | undefined,
  filters?: { requirement_type?: string; status?: string },
) {
  return useQuery({
    queryKey: ['requirements', projectId, filters],
    queryFn: () => fetchRequirements(projectId!, filters),
    enabled: !!projectId,
    staleTime: 30_000,
  });
}

export function useRequirementDetail(
  projectId: string | undefined,
  requirementId: string | undefined,
) {
  return useQuery({
    queryKey: ['requirement', projectId, requirementId],
    queryFn: () => fetchRequirementDetail(projectId!, requirementId!),
    enabled: !!projectId && !!requirementId,
  });
}

export function useRequirementVersions(
  projectId: string | undefined,
  requirementId: string | undefined,
) {
  return useQuery({
    queryKey: ['requirementVersions', projectId, requirementId],
    queryFn: () => fetchRequirementVersions(projectId!, requirementId!),
    enabled: !!projectId && !!requirementId,
  });
}

export function useRequirementVersionDetail(
  projectId: string | undefined,
  requirementId: string | undefined,
  versionNumber: number | undefined,
) {
  return useQuery({
    queryKey: ['requirementVersion', projectId, requirementId, versionNumber],
    queryFn: () => fetchRequirementVersionDetail(projectId!, requirementId!, versionNumber!),
    enabled: !!projectId && !!requirementId && versionNumber !== undefined,
  });
}
