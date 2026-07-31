import { z } from 'zod';

export const projectOverviewSchema = z.object({
  id: z.string().uuid(),
  name: z.string(),
  description: z.string().nullable(),
  goal: z.string().nullable(),
  tags: z.array(z.string()),
  status: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
  document_count: z.number().int(),
  requirement_count: z.number().int(),
  pending_review_count: z.number().int(),
  confirmed_requirement_count: z.number().int(),
});

export const projectSchema = z.object({
  id: z.string().uuid(),
  name: z.string(),
  description: z.string().nullable(),
  goal: z.string().nullable(),
  tags: z.array(z.string()),
  status: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const createProjectSchema = z.object({
  name: z
    .string()
    .min(1, '项目名称不能为空')
    .max(200, '项目名称不能超过200个字符'),
  description: z
    .string()
    .min(1, '项目简介不能为空')
    .max(2000, '项目简介不能超过2000个字符'),
  goal: z
    .string()
    .min(1, '项目目标不能为空')
    .max(2000, '项目目标不能超过2000个字符'),
  status: z.enum(['planning', 'active', 'completed']).optional(),
  tags: z.array(z.string()).optional(),
});

export type ProjectOverview = z.infer<typeof projectOverviewSchema>;
export type ProjectInfo = z.infer<typeof projectSchema>;
export type CreateProjectInput = z.infer<typeof createProjectSchema>;
