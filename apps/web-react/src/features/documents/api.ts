import { apiClient } from '@/api/client';
import {
  documentSchema,
  documentVersionSchema,
  ingestionVersionSchema,
} from './schemas';
import type { DocumentInfo, DocumentVersion, IngestionVersion, CreateDocumentInput } from './schemas';

export async function fetchDocuments(projectId: string): Promise<DocumentInfo[]> {
  const raw = await apiClient.get<unknown[]>(`/projects/${projectId}/documents`);
  return raw.map((item) => documentSchema.parse(item));
}

export async function createDocument(
  projectId: string,
  input: CreateDocumentInput,
): Promise<DocumentInfo> {
  const raw = await apiClient.post<unknown>(`/projects/${projectId}/documents`, input);
  return documentSchema.parse(raw);
}

export async function fetchDocumentVersions(
  projectId: string,
  documentId: string,
): Promise<DocumentVersion[]> {
  const raw = await apiClient.get<unknown[]>(
    `/projects/${projectId}/documents/${documentId}/versions`,
  );
  return raw.map((item) => documentVersionSchema.parse(item));
}

export async function uploadVersion(
  projectId: string,
  documentId: string,
  file: File,
): Promise<IngestionVersion> {
  const formData = new FormData();
  formData.append('file', file);
  // Use fetch directly for FormData since apiClient doesn't support it cleanly
  const response = await fetch(`/api/projects/${projectId}/documents/${documentId}/versions/upload`, {
    method: 'POST',
    body: formData,
  });
  if (!response.ok) {
    const text = await response.text().catch(() => '');
    throw new Error(text || `上传失败（${response.status}）`);
  }
  const raw = await response.json();
  return ingestionVersionSchema.parse(raw);
}

export async function pasteVersion(
  projectId: string,
  documentId: string,
  text: string,
): Promise<IngestionVersion> {
  const raw = await apiClient.post<unknown>(
    `/projects/${projectId}/documents/${documentId}/versions/paste`,
    { text },
  );
  return ingestionVersionSchema.parse(raw);
}
