/**
 * Behavior regression test: submit_for_human_review bumps the WorkOrder
 * row_version server-side, but the frontend reads the next write's
 * expected_row_version from the workOrderLifecycle query. Without invalidating
 * workOrderLifecycle on submit success, the cached lifecycle keeps the
 * pre-submit row_version and the next Human Review save sends a stale
 * expected_row_version → 409 row_version conflict.
 *
 * This asserts the actual behavior (lifecycle refetches to the new row_version
 * after submit), not the implementation detail (invalidateQueries was called).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';

// ── Mocks ──

const mockSubmitForHumanReview = vi.fn();
const mockFetchWorkOrderLifecycle = vi.fn();

vi.mock('@/features/work-orders/api', () => ({
  submitForHumanReview: (...args: unknown[]) => mockSubmitForHumanReview(...args),
}));

vi.mock('@/features/work-orders/lifecycle-api', () => ({
  fetchWorkOrderLifecycle: (...args: unknown[]) => mockFetchWorkOrderLifecycle(...args),
}));

// ── Subject under test ──

import { useSubmitForHumanReview } from '@/features/work-orders/hooks';
import { useWorkOrderLifecycle } from '@/features/work-orders/lifecycle-hooks';
import type { LifecycleDetail } from '@/features/work-orders/lifecycle-schemas';

// ── Helpers ──

interface WrapperProps { children: ReactNode }
function makeWrapper(qc: QueryClient) {
  return function Wrapper({ children }: WrapperProps) {
    return (
      <QueryClientProvider client={qc}>
        {children}
      </QueryClientProvider>
    );
  };
}

const PID = 'cdde91c8-6b97-4b3c-ae9e-ca23f8a4b8a6';
const WID = 'a22f9789-d40c-413c-af50-f28ec398fe99';

function makeLifecycle(rowVersion: number): LifecycleDetail {
  return { row_version: rowVersion } as LifecycleDetail;
}

describe('useSubmitForHumanReview — lifecycle stale row_version', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    mockSubmitForHumanReview.mockReset();
    mockFetchWorkOrderLifecycle.mockReset();
  });

  it('refetches lifecycle to the new row_version after successful submit', async () => {
    // Pre-submit lifecycle row_version = 3; post-submit refetch returns 4.
    mockFetchWorkOrderLifecycle
      .mockResolvedValueOnce(makeLifecycle(3))
      .mockResolvedValue(makeLifecycle(4));
    // submit_for_human_review success → server bumps WorkOrder row_version to 4.
    mockSubmitForHumanReview.mockResolvedValueOnce({ row_version: 4 });

    const wrapper = makeWrapper(qc);
    const { result } = renderHook(
      () => ({
        lifecycle: useWorkOrderLifecycle(PID, WID),
        submit: useSubmitForHumanReview(PID, WID),
      }),
      { wrapper },
    );

    // Lifecycle loads with the pre-submit row_version.
    await waitFor(() => {
      expect(result.current.lifecycle.data?.row_version).toBe(3);
    });

    // Submit for human review.
    await act(async () => {
      await result.current.submit.mutateAsync();
    });

    // Behavior: lifecycle must refetch and expose the NEW row_version (4),
    // not the stale pre-submit value (3).
    await waitFor(() => {
      expect(result.current.lifecycle.data?.row_version).toBe(4);
    });
  });
});
