import { z } from 'zod';

// ── Lifecycle Detail ──
export const editLockStatusSchema = z.object({
  is_locked: z.boolean().optional(),
  lock_token: z.string().nullable().optional(),
  owner_client_session_id: z.string().nullable().optional(),
  acquired_at: z.string().nullable().optional(),
  expires_at: z.string().nullable().optional(),
  is_owner: z.boolean().optional(),
  is_expired: z.boolean().optional(),
  locked_by_current_session: z.boolean().optional(),
  locked_by_other_session: z.boolean().optional(),
}).nullable().optional();

export const cancellationInfoSchema = z.object({
  cancellation_requested: z.boolean().optional(),
  cancellation_status: z.string().nullable().optional(),
  can_request_cancellation: z.boolean().optional(),
  can_immediate_void: z.boolean().optional(),
}).nullable().optional();

export const stagePermissionSchema = z.object({
  state: z.string(),
  can_save: z.boolean().optional(),
  can_submit: z.boolean().optional(),
  can_edit_results: z.boolean().optional(),
  can_run_again: z.boolean().optional(),
  can_submit_human_review: z.boolean().optional(),
  can_save_decisions: z.boolean().optional(),
  can_complete_review: z.boolean().optional(),
  can_retry_registration: z.boolean().optional(),
});

export const lifecycleDetailSchema = z.object({
  id: z.string().uuid(),
  project_id: z.string().uuid(),
  family_id: z.string().uuid(),
  workflow_version: z.number().int(),
  user_business_version: z.string().nullable().optional(),
  source_work_order_id: z.string().uuid().nullable().optional(),
  phase: z.string(),
  status: z.string(),
  row_version: z.number().int(),
  is_latest_version: z.boolean(),
  is_current_effective_version: z.boolean(),
  has_unfinished_version: z.boolean().optional(),
  unfinished_work_order_id: z.string().uuid().nullable().optional(),
  can_edit: z.boolean(),
  can_re_review: z.boolean(),
  can_void: z.boolean(),
  readonly_reason: z.string().nullable(),
  edit_lock: editLockStatusSchema,
  cancellation: cancellationInfoSchema,
  current_review_run: z.string().uuid().nullable().optional(),
  registration_summary: z.unknown().nullable().optional(),
  stage_permissions: z.record(z.string(), stagePermissionSchema).optional(),
  previous_version_reference_available: z.boolean().optional(),
  created_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});

// ── Previous Version Reference ──
export const previousVersionRefSchema = z.object({
  source_work_order_id: z.string().uuid(),
  source_workflow_version: z.number().int(),
  source_name: z.string(),
  source_user_business_version: z.string().nullable().optional(),
  source_phase: z.string(),
  source_status: z.string(),
  source_original_requirement: z.string(),
  source_background: z.string().nullable().optional(),
  source_ai_review_goal: z.string().nullable().optional(),
});

// ── Edit Lock ──
export const editLockResponseSchema = z.object({
  lock_token: z.string().uuid(),
  owner_client_session_id: z.string(),
  acquired_at: z.string(),
  expires_at: z.string(),
  is_owner: z.boolean().optional(),
  is_expired: z.boolean().optional(),
  locked_by_other_session: z.boolean().optional(),
});

export const heartbeatResponseSchema = z.object({
  lock_token: z.string().uuid(),
  expires_at: z.string(),
});

export type LifecycleDetail = z.infer<typeof lifecycleDetailSchema>;
export type EditLockStatus = z.infer<typeof editLockStatusSchema>;
export type PreviousVersionRef = z.infer<typeof previousVersionRefSchema>;
export type EditLockResponse = z.infer<typeof editLockResponseSchema>;
export type HeartbeatResponse = z.infer<typeof heartbeatResponseSchema>;
export type StagePermission = z.infer<typeof stagePermissionSchema>;
