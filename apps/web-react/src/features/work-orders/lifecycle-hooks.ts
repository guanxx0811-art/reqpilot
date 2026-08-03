import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchWorkOrderLifecycle,
  fetchPreviousVersionReference,
  reReviewWorkOrder,
  voidWorkOrder,
  acquireEditLock,
  heartbeatEditLock,
  releaseEditLock,
} from './lifecycle-api';
import { useCallback, useEffect, useRef, useState } from 'react';

// ── Stable client session ID per browser tab ──
const SESSION_KEY = 'reqpilot.work-order.client-session-id';

function getClientSessionId(): string {
  try {
    let id = sessionStorage.getItem(SESSION_KEY);
    if (!id) {
      id = crypto.randomUUID();
      sessionStorage.setItem(SESSION_KEY, id);
    }
    return id;
  } catch {
    return crypto.randomUUID();
  }
}

// ── Lifecycle Query ──
const lifecycleKey = (projectId: string, woId: string, clientSessionId?: string) =>
  ['workOrderLifecycle', projectId, woId, clientSessionId ?? ''] as const;

export function useWorkOrderLifecycle(projectId: string | undefined, woId: string | undefined, clientSessionId?: string) {
  return useQuery({
    queryKey: lifecycleKey(projectId!, woId!, clientSessionId),
    queryFn: () => fetchWorkOrderLifecycle(projectId!, woId!, clientSessionId),
    enabled: !!projectId && !!woId,
    staleTime: 10_000,
  });
}

// ── Previous Version Reference ──
export function usePreviousVersionRef(projectId: string | undefined, woId: string | undefined) {
  return useQuery({
    queryKey: ['prevVersionRef', projectId, woId],
    queryFn: () => fetchPreviousVersionReference(projectId!, woId!),
    enabled: !!projectId && !!woId,
  });
}

// ── Re-Review ──
export function useReReview(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (workOrderId: string) => reReviewWorkOrder(projectId, workOrderId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['workOrders', projectId] });
      qc.invalidateQueries({ queryKey: ['workOrderLifecycle', projectId] });
    },
  });
}

// ── Void ──
export function useVoidWorkOrder(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (workOrderId: string) => voidWorkOrder(projectId, workOrderId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['workOrders', projectId] });
      qc.invalidateQueries({ queryKey: ['workOrderLifecycle', projectId] });
    },
  });
}

// ── Edit Lock Hook ──
interface EditLockState {
  lockToken: string | null;
  isOwner: boolean;
  isLockedByOther: boolean;
  expiresAt: string | null;
  isLocked: boolean;
  acquire: () => Promise<void>;
  release: () => Promise<void>;
}

const HEARTBEAT_INTERVAL = 3 * 60 * 1000; // 3 minutes (lock expires at 10 min)

export function useWorkOrderEditLock(
  projectId: string | undefined,
  workOrderId: string | undefined,
  canEdit: boolean,
): EditLockState {
  const qc = useQueryClient();
  const clientSessionId = useRef(getClientSessionId());
  const [lockToken, setLockToken] = useState<string | null>(null);
  const [isOwner, setIsOwner] = useState(false);
  const [isLockedByOther, setIsLockedByOther] = useState(false);
  const [expiresAt, setExpiresAt] = useState<string | null>(null);
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const lockTokenRef = useRef<string | null>(null);

  // Keep ref in sync
  useEffect(() => { lockTokenRef.current = lockToken; }, [lockToken]);

  // Query existing lock state from lifecycle
  const { data: lifecycle } = useWorkOrderLifecycle(projectId, workOrderId, clientSessionId.current);

  useEffect(() => {
    if (!lifecycle || !canEdit) return;
    const lock = lifecycle.edit_lock;
    if (lock && typeof lock === 'object' && !Array.isArray(lock)) {
      const lo = lock as Record<string, unknown>;
      if (lo.is_owner && lo.lock_token) {
        setLockToken(lo.lock_token as string);
        setIsOwner(true);
        setExpiresAt(lo.expires_at as string ?? null);
      } else if (lo.locked_by_other_session) {
        setIsLockedByOther(true);
      }
    }
  }, [lifecycle, canEdit]);

  // Heartbeat
  useEffect(() => {
    if (!isOwner || !lockToken || !projectId || !workOrderId) return;
    const run = async () => {
      try {
        const result = await heartbeatEditLock(projectId, workOrderId, clientSessionId.current, lockToken);
        setExpiresAt(result.expires_at);
      } catch {
        // Lock lost
        setIsOwner(false);
        setLockToken(null);
        setIsLockedByOther(true);
      }
    };
    heartbeatRef.current = setInterval(run, HEARTBEAT_INTERVAL);

    // Visibility change: re-verify lock
    const onVisible = () => { run(); };
    document.addEventListener('visibilitychange', onVisible);

    return () => {
      if (heartbeatRef.current) clearInterval(heartbeatRef.current);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [isOwner, lockToken, projectId, workOrderId]);

  // Release on unmount
  useEffect(() => {
    const sessionId = clientSessionId.current;
    return () => {
      const token = lockTokenRef.current;
      if (token && projectId && workOrderId) {
        releaseEditLock(projectId!, workOrderId!, sessionId, token).catch(() => {});
      }
    };
  }, [projectId, workOrderId]);

  const acquire = useCallback(async () => {
    if (!projectId || !workOrderId || !canEdit) return;
    try {
      const result = await acquireEditLock(projectId, workOrderId, clientSessionId.current);
      setLockToken(result.lock_token);
      setIsOwner(true);
      setIsLockedByOther(false);
      setExpiresAt(result.expires_at);
      qc.invalidateQueries({ queryKey: lifecycleKey(projectId, workOrderId, clientSessionId.current) });
    } catch {
      setIsLockedByOther(true);
    }
  }, [projectId, workOrderId, canEdit, qc]);

  const release = useCallback(async () => {
    const token = lockTokenRef.current;
    if (!token || !projectId || !workOrderId) return;
    try {
      await releaseEditLock(projectId, workOrderId, clientSessionId.current, token);
    } catch { /* best-effort */ }
    setLockToken(null);
    setIsOwner(false);
    setIsLockedByOther(false);
    setExpiresAt(null);
    qc.invalidateQueries({ queryKey: lifecycleKey(projectId, workOrderId, clientSessionId.current) });
  }, [projectId, workOrderId, qc]);

  return {
    lockToken,
    isOwner,
    isLockedByOther,
    expiresAt,
    isLocked: !!lockToken || isLockedByOther,
    acquire,
    release,
  };
}
