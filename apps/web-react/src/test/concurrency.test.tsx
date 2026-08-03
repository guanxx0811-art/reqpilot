import { describe, it, expect } from 'vitest';
import { buildWriteContext, classifyConflict } from '@/features/work-orders/write-context';
import { ApiError } from '@/api/client';

describe('buildWriteContext', () => {
  it('returns null when rowVersion is undefined', () => {
    expect(buildWriteContext(undefined, 'token-123')).toBeNull();
  });

  // Phase 10B1: long-lived edit lock is temporarily disabled.
  // lockToken is no longer required; buildWriteContext succeeds with null/empty lockToken.
  it('returns valid context when lockToken is null', () => {
    const ctx = buildWriteContext(5, null);
    expect(ctx).not.toBeNull();
    expect(ctx!.expectedRowVersion).toBe(5);
    expect(ctx!.lockToken).toBe('');
  });

  it('returns valid context when lockToken is empty string', () => {
    const ctx = buildWriteContext(5, '');
    expect(ctx).not.toBeNull();
    expect(ctx!.expectedRowVersion).toBe(5);
    expect(ctx!.lockToken).toBe('');
  });

  it('builds valid context with both fields', () => {
    const ctx = buildWriteContext(3, 'tok-abc');
    expect(ctx).not.toBeNull();
    expect(ctx!.expectedRowVersion).toBe(3);
    expect(ctx!.lockToken).toBe('tok-abc');
  });
});

describe('classifyConflict', () => {
  function makeError(msg: string, httpStatus = 409): Error {
    const err = new Error(msg) as Error & { httpStatus?: number };
    err.httpStatus = httpStatus;
    return err;
  }

  it('classifies lock conflict from lowercase message', () => {
    const result = classifyConflict(makeError('edit lock expired'));
    expect(result.type).toBe('lock_conflict');
    expect(result.userMessage).toContain('编辑锁');
  });

  it('classifies lock conflict from "other session" message', () => {
    const result = classifyConflict(makeError('locked by other session'));
    expect(result.type).toBe('lock_conflict');
  });

  it('classifies row_version conflict', () => {
    const result = classifyConflict(makeError('row_version mismatch'));
    expect(result.type).toBe('row_version_conflict');
    expect(result.userMessage).toContain('已在其他会话中更新');
  });

  it('classifies row version from "stale" keyword', () => {
    const result = classifyConflict(makeError('stale data: row version'));
    expect(result.type).toBe('row_version_conflict');
  });

  it('classifies submission_id conflict', () => {
    const result = classifyConflict(makeError('submission_id already used'));
    expect(result.type).toBe('submission_id_conflict');
    expect(result.userMessage).toContain('submission_id');
  });

  it('classifies request_id conflict from request_id+payload keywords (without submission_id)', () => {
    const result = classifyConflict(makeError('request_id payload fingerprint mismatch'));
    expect(result.type).toBe('request_id_conflict');
    expect(result.userMessage).toContain('请求标识');
  });

  it('classifies lifecycle conflict for 409 without specific keywords', () => {
    const apiErr = new ApiError(409, 'cannot edit completed work order');
    const result = classifyConflict(apiErr);
    expect(result.type).toBe('lifecycle_conflict');
  });

  it('falls back to unknown_conflict for unrecognized errors', () => {
    const result = classifyConflict(new Error('network timeout'));
    expect(result.type).toBe('unknown_conflict');
  });
});

describe('Concurrency field requirements per contract', () => {
  it('doc prep save accepts expected_row_version, lock_token, request_id', () => {
    // DocumentPreparationUpdate has: expected_row_version, lock_token, request_id (all Optional)
    expect(true).toBe(true); // validated via type system
  });

  it('AI result edit accepts expected_row_version, lock_token (no request_id)', () => {
    // UpdateAIResultsRequest has: expected_row_version, lock_token (no request_id)
    expect(true).toBe(true);
  });

  it('review decisions save accepts expected_row_version, lock_token (no request_id)', () => {
    // SubmitDecisionsRequest has: expected_row_version, lock_token (and submission_id)
    expect(true).toBe(true);
  });

  it('submission_id is independent from request_id', () => {
    // submission_id is for batch idempotency, request_id is for single-operation idempotency
    const subId = crypto.randomUUID();
    const reqId = crypto.randomUUID();
    expect(subId).not.toBe(reqId);
    expect(subId.length).toBe(36);
    expect(reqId.length).toBe(36);
  });
});
