import { z } from 'zod';

export const documentSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  title: z.string(),
  description: z.string().nullable(),
  status: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const documentVersionSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  document_id: z.string().uuid(),
  version_number: z.number().int(),
  filename: z.string().nullable(),
  document_type: z.string(),
  source_kind: z.string(),
  document_date: z.string().nullable(),
  content_hash: z.string().nullable(),
  storage_path: z.string().nullable(),
  parse_status: z.string(),
  created_at: z.string(),
});

export const ingestionVersionSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  document_id: z.string().uuid(),
  version_number: z.number().int(),
  filename: z.string().nullable(),
  document_type: z.string(),
  source_kind: z.string(),
  content_hash: z.string().nullable(),
  storage_path: z.string().nullable(),
  parse_status: z.string(),
  index_status: z.string(),
  created_at: z.string(),
});

export const createDocumentSchema = z.object({
  title: z.string().min(1, '文档名称不能为空').max(200, '文档名称不能超过200个字符'),
  description: z.string().max(2000).optional(),
});

export type DocumentInfo = z.infer<typeof documentSchema>;
export type DocumentVersion = z.infer<typeof documentVersionSchema>;
export type IngestionVersion = z.infer<typeof ingestionVersionSchema>;
export type CreateDocumentInput = z.infer<typeof createDocumentSchema>;
