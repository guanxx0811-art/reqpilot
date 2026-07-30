import { z } from 'zod';

export const reviewRunSummarySchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  review_goal: z.string().nullable(),
  status: z.string(),
  created_at: z.string().nullable(),
  updated_at: z.string().nullable(),
  started_at: z.string().nullable(),
  completed_at: z.string().nullable(),
});

export type ReviewRunSummary = z.infer<typeof reviewRunSummarySchema>;
