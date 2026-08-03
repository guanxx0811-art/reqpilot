/**
 * Write context and concurrency utilities for WorkOrder write operations.
 *
 * Centralizes expected_row_version, lock_token, request_id management
 * and 409 conflict classification across the three write flows.
 */
import { useRef, useCallback } from 'react';

// ── Write Context ──

export interface WorkOrderWriteContext {
  expectedRowVersion: number;
  lockToken: string;
}

export function buildWriteContext(
  rowVersion: number | undefined,
  lockToken: string | null,
): WorkOrderWriteContext | null {
  // Phase 10B1: long-lived edit lock is temporarily disabled.
  // Optimistic concurrency is enforced by row_version.
  if (rowVersion == null) return null;
  return { expectedRowVersion: rowVersion, lockToken: lockToken ?? '' };
}

/**
 * Hard write guard — throws if write context cannot be built.
 * Callers MUST use this before invoking any write mutation.
 * A thrown WriteBlockedError means the frontend must NOT send the HTTP request.
 */
export class WriteBlockedError extends Error {
  constructor(public readonly reason: string) {
    super(`写入被阻断：${reason}`);
    this.name = 'WriteBlockedError';
  }
}

export function requireWriteContext(
  rowVersion: number | undefined,
  lockToken: string | null,
  canEdit: boolean,
): WorkOrderWriteContext {
  if (!canEdit) {
    throw new WriteBlockedError('当前工作单不可编辑（已完成、已取消或只读状态）。');
  }
  if (rowVersion == null) {
    throw new WriteBlockedError('缺少 row_version。');
  }
  // Phase 10B1: long-lived edit lock is temporarily disabled.
  // Optimistic concurrency is enforced by row_version.
  return { expectedRowVersion: rowVersion, lockToken: lockToken ?? '' };
}

// ── Request ID Hook ──

export function useRequestId() {
  const currentIdRef = useRef<string | null>(null);
  const lastPayloadRef = useRef<string | null>(null);

  const getRequestId = useCallback((payloadFingerprint: string): string => {
    if (currentIdRef.current && lastPayloadRef.current === payloadFingerprint) {
      // Same payload — reuse request_id for retry
      return currentIdRef.current;
    }
    // New or changed payload — generate new request_id
    const newId = crypto.randomUUID();
    currentIdRef.current = newId;
    lastPayloadRef.current = payloadFingerprint;
    return newId;
  }, []);

  const clearRequestId = useCallback(() => {
    currentIdRef.current = null;
    lastPayloadRef.current = null;
  }, []);

  return { getRequestId, clearRequestId };
}

// ── 409 Conflict Classification ──

export type ConflictType =
  | 'lock_conflict'
  | 'row_version_conflict'
  | 'request_id_conflict'
  | 'submission_id_conflict'
  | 'lifecycle_conflict'
  | 'unknown_conflict';

export interface ConflictResult {
  type: ConflictType;
  userMessage: string;
}

const LOCK_KEYWORDS = ['lock', 'edit lock', 'locked', 'other session', 'expired'];
const ROW_VERSION_KEYWORDS = ['row_version', 'row version', 'stale', 'updated in another session'];
const REQUEST_ID_KEYWORDS = ['request_id', 'request id', 'payload', 'fingerprint'];
const SUBMISSION_ID_KEYWORDS = ['submission_id', 'submission id', 'idempotent'];

export function classifyConflict(error: Error): ConflictResult {
  const msg = (error.message || '').toLowerCase();

  if (LOCK_KEYWORDS.some(k => msg.includes(k))) {
    return {
      type: 'lock_conflict',
      userMessage: '当前编辑锁已失效或由其他会话持有，页面已切换为只读。',
    };
  }
  // request_id conflict: detected by request_id keywords (does NOT require submission_id)
  if (REQUEST_ID_KEYWORDS.some(k => msg.includes(k)) && !SUBMISSION_ID_KEYWORDS.some(k => msg.includes(k))) {
    return {
      type: 'request_id_conflict',
      userMessage: '本次请求标识已对应其他内容，请重新发起保存。',
    };
  }
  // submission_id conflict (may also contain request_id keywords)
  if (SUBMISSION_ID_KEYWORDS.some(k => msg.includes(k))) {
    return {
      type: 'submission_id_conflict',
      userMessage: '提交标识冲突：submission_id 已使用但 payload 不同。',
    };
  }
  if (ROW_VERSION_KEYWORDS.some(k => msg.includes(k))) {
    return {
      type: 'row_version_conflict',
      userMessage: '工作单内容已在其他会话中更新，请刷新最新数据后重新确认本次修改。',
    };
  }
  // 409 status without specific keywords — likely lifecycle conflict
  if (error.name === 'ApiError' && (error as { httpStatus?: number }).httpStatus === 409) {
    return {
      type: 'lifecycle_conflict',
      userMessage: '操作与当前工作单状态冲突，请刷新页面查看最新状态。',
    };
  }
  return {
    type: 'unknown_conflict',
    userMessage: '操作冲突，请重试。',
  };
}
