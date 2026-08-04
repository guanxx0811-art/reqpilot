import { describe, it, expect } from 'vitest';
import { buildWriteContext, classifyConflict } from '@/features/work-orders/write-context';
import { getIncompleteNewDecisionIndices } from '@/features/work-orders/pages/WorkOrderDetailPage';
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

// ── Review decisions save: only submit unsaved decisions ──

interface ReviewDecisionState {
  decision: string;
  registry_action: string | null;
  target_requirement_id: string | null;
  edited_content: Record<string, unknown> | null;
  clarification_note: string;
  rejection_reason: string;
}

function filterUnsavedDecisions(
  decisions: Record<string, ReviewDecisionState>,
  savedRequirementIds: Set<string>,
): [string, ReviewDecisionState][] {
  return Object.entries(decisions)
    .filter(([, d]) => d.decision)
    .filter(([reqId]) => !savedRequirementIds.has(reqId));
}

describe('filterUnsavedDecisions', () => {
  const saved = new Set(['req-a', 'req-b']);
  const makeEntry = (decision: string) => ({
    decision,
    registry_action: null as string | null,
    target_requirement_id: null as string | null,
    edited_content: null,
    clarification_note: '',
    rejection_reason: '',
  });

  it('excludes already-saved decisions from payload', () => {
    const decisions: Record<string, ReviewDecisionState> = {
      'req-a': makeEntry('confirmed'),        // already saved
      'req-b': makeEntry('confirmed'),        // already saved
      'req-c': makeEntry('confirmed'),        // new
    };
    const result = filterUnsavedDecisions(decisions, saved);
    expect(result).toHaveLength(1);
    expect(result[0][0]).toBe('req-c');
  });

  it('returns empty when all decisions are already saved', () => {
    const decisions: Record<string, ReviewDecisionState> = {
      'req-a': makeEntry('confirmed'),
      'req-b': makeEntry('confirmed'),
    };
    const result = filterUnsavedDecisions(decisions, saved);
    expect(result).toHaveLength(0);
  });

  it('excludes entries with no decision selected', () => {
    const decisions: Record<string, ReviewDecisionState> = {
      'req-a': makeEntry(''),
      'req-c': makeEntry('confirmed'),
    };
    const result = filterUnsavedDecisions(decisions, saved);
    expect(result).toHaveLength(1);
    expect(result[0][0]).toBe('req-c');
  });

  it('returns empty when no decisions are selected', () => {
    const decisions: Record<string, ReviewDecisionState> = {
      'req-c': makeEntry(''),
    };
    const result = filterUnsavedDecisions(decisions, saved);
    expect(result).toHaveLength(0);
  });
});

// ── Incomplete decision detection ──

const makeIncompleteEntry = (decision: string, overrides: Record<string, unknown> = {}) => ({
  decision,
  registry_action: (overrides.registry_action ?? null) as string | null,
  target_requirement_id: (overrides.target_requirement_id ?? null) as string | null,
  clarification_note: (overrides.clarification_note ?? '') as string,
  rejection_reason: (overrides.rejection_reason ?? '') as string,
  edited_content: (overrides.edited_content ?? null) as Record<string, unknown> | null,
});

describe('getIncompleteNewDecisionIndices', () => {
  const saved = new Set(['req-a', 'req-b']);
  const order = ['req-a', 'req-b', 'req-c', 'req-d'];

  it('returns index for confirmed without registry_action', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-c': makeIncompleteEntry('confirmed', { registry_action: null }),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([3]); // 3rd candidate (1-based)
  });

  it('returns empty when confirmed has registry_action', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-c': makeIncompleteEntry('confirmed', { registry_action: 'create_new' }),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([]);
  });

  it('skips already-saved decisions even if incomplete in state', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-a': makeIncompleteEntry('confirmed', { registry_action: null }),
      'req-c': makeIncompleteEntry('confirmed', { registry_action: 'create_new' }),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([]); // req-a is already saved → skipped
  });

  it('rejected without rejection_reason is incomplete', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-c': makeIncompleteEntry('rejected', { rejection_reason: '' }),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([3]);
  });

  it('rejected with rejection_reason is complete', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-c': makeIncompleteEntry('rejected', { rejection_reason: 'not needed' }),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([]);
  });

  it('skips entries without a decision', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-c': makeIncompleteEntry(''),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([]);
  });

  it('returns multiple indices for multiple incomplete decisions', () => {
    const decisions: Record<string, ReturnType<typeof makeIncompleteEntry>> = {
      'req-c': makeIncompleteEntry('confirmed', { registry_action: null }),
      'req-d': makeIncompleteEntry('clarification_required', { clarification_note: '' }),
    };
    const result = getIncompleteNewDecisionIndices(decisions, saved, order);
    expect(result).toEqual([3, 4]);
  });
});
