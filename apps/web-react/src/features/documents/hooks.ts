import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchDocuments,
  createDocument,
  fetchDocumentVersions,
  uploadVersion,
  pasteVersion,
} from './api';
import type { CreateDocumentInput } from './schemas';

export function useDocuments(projectId: string | undefined) {
  return useQuery({
    queryKey: ['documents', projectId],
    queryFn: () => fetchDocuments(projectId!),
    enabled: !!projectId,
    staleTime: 30_000,
  });
}

export function useCreateDocument(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateDocumentInput) => createDocument(projectId, input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', projectId] });
    },
  });
}

export function useDocumentVersions(projectId: string | undefined, documentId: string | undefined) {
  return useQuery({
    queryKey: ['documentVersions', projectId, documentId],
    queryFn: () => fetchDocumentVersions(projectId!, documentId!),
    enabled: !!projectId && !!documentId,
  });
}

export function useUploadVersion(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, file }: { documentId: string; file: File }) =>
      uploadVersion(projectId, documentId, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', projectId] });
      queryClient.invalidateQueries({ queryKey: ['documentVersions', projectId] });
    },
  });
}

export function usePasteVersion(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, text }: { documentId: string; text: string }) =>
      pasteVersion(projectId, documentId, text),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', projectId] });
      queryClient.invalidateQueries({ queryKey: ['documentVersions', projectId] });
    },
  });
}
