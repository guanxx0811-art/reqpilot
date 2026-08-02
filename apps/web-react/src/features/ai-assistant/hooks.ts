import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useBrainstormApi } from './context';
import { readinessKey } from './story-hooks';
import type { AssistantMessageView, BrainstormTurnView } from './schemas';

// ── Query Keys ──

const SESSIONS_ROOT = ['assistantSessions'] as const;
const sessionsKey = (filters?: { projectId?: string; search?: string }) =>
  [...SESSIONS_ROOT, filters] as const;
const sessionKey = (sessionId: string) => ['assistantSession', sessionId] as const;
const messagesKey = (sessionId: string) => ['assistantMessages', sessionId] as const;
const conclusionsKey = (sessionId: string) =>
  ['assistantConclusions', sessionId] as const;
const revisionsKey = (sessionId: string, itemId: string) =>
  ['assistantRevisions', sessionId, itemId] as const;
const contextSelectionsKey = (sessionId: string) =>
  ['assistantContextSelections', sessionId] as const;

// ── Session Hooks ──

export function useSessions(filters?: { projectId?: string; search?: string }) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: sessionsKey(filters),
    queryFn: () => api.listSessions(filters ?? {}),
    staleTime: 15_000,
  });
}

export function useSession(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: sessionKey(sessionId!),
    queryFn: () => api.getSession(sessionId!),
    enabled: !!sessionId,
  });
}

// ── Mutation Hooks ──

export function useCreateTemporarySession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.createTemporarySession(),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useRenameSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      title,
    }: {
      sessionId: string;
      title: string;
    }) => api.renameSession(sessionId, title),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useArchiveSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.archiveSession(sessionId),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useRestoreSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.restoreSession(sessionId),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
      qc.setQueryData(sessionKey(s.id), s);
    },
  });
}

export function useDeleteSession() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.deleteSession(sessionId),
    onSuccess: (_data, sessionId) => {
      qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
      qc.removeQueries({ queryKey: sessionKey(sessionId) });
    },
  });
}

// ── Message / Turn Hooks ──

export function useMessages(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: messagesKey(sessionId!),
    queryFn: () => api.listMessages(sessionId!),
    enabled: !!sessionId,
  });
}

interface SendTurnContext {
  previousMessages: AssistantMessageView[] | undefined;
  optimisticUserId: string;
  optimisticAssistantId: string;
}

export function useSendTurn() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation<
    BrainstormTurnView,
    Error,
    { sessionId: string; content: string },
    SendTurnContext
  >({
    mutationFn: async ({ sessionId, content }) => {
      const result = await api.sendTurn(sessionId, content);
      if (result.status === 'failed') {
        throw new Error('AI 请求失败，请重试');
      }
      return result;
    },
    onMutate: async ({ sessionId, content }) => {
      // 取消正在进行的 messages 查询，防止覆盖乐观更新
      await qc.cancelQueries({ queryKey: messagesKey(sessionId) });

      // 保存当前快照
      const previousMessages = qc.getQueryData<AssistantMessageView[]>(
        messagesKey(sessionId),
      );

      // 生成 client-only ID（不是合法 UUID，确保不与服务端 ID 碰撞）
      const ts = Date.now();
      const optimisticUserId = `client-${ts}-${Math.random().toString(36).slice(2, 9)}`;
      const optimisticAssistantId = `client-loading-${ts}-${Math.random().toString(36).slice(2, 9)}`;

      const optimisticUser: AssistantMessageView = {
        id: optimisticUserId,
        sessionId,
        role: 'user',
        content,
        status: 'complete',
        structuredExtractionStatus: null,
        turnContextNote: null,
        createdAt: new Date().toISOString(),
      };

      const optimisticAssistant: AssistantMessageView = {
        id: optimisticAssistantId,
        sessionId,
        role: 'assistant',
        content: '',
        status: 'complete',
        structuredExtractionStatus: null,
        turnContextNote: null,
        createdAt: new Date().toISOString(),
      };

      qc.setQueryData<AssistantMessageView[]>(messagesKey(sessionId), [
        ...(previousMessages || []),
        optimisticUser,
        optimisticAssistant,
      ]);

      return { previousMessages, optimisticUserId, optimisticAssistantId };
    },
    onSuccess: (data, { sessionId }, context) => {
      if (!context) return;

      const current =
        qc.getQueryData<AssistantMessageView[]>(messagesKey(sessionId)) || [];

      // 移除乐观条目
      const filtered = current.filter(
        (m) =>
          m.id !== context.optimisticUserId &&
          m.id !== context.optimisticAssistantId,
      );

      // 插入真实消息
      const realMessages: AssistantMessageView[] = [];
      if (data.userMessage) {
        realMessages.push(data.userMessage);
      }
      if (data.assistantMessage) {
        realMessages.push(data.assistantMessage);
      }

      qc.setQueryData<AssistantMessageView[]>(messagesKey(sessionId), [
        ...filtered,
        ...realMessages,
      ]);
    },
    onError: (_error, { sessionId }, context) => {
      if (context?.previousMessages !== undefined) {
        // 回滚到发送前快照（保留用户消息但移除 loading 指示器）
        // 乐观用户消息转标记为 failed
        const previous = context.previousMessages;
        if (previous) {
          // 如果发送前有消息，回滚到之前状态
          qc.setQueryData<AssistantMessageView[]>(
            messagesKey(sessionId),
            previous,
          );
        } else {
          // 如果发送前为空，保留用户消息并标记失败
          const current =
            qc.getQueryData<AssistantMessageView[]>(
              messagesKey(sessionId),
            ) || [];
          const marked = current
            .filter((m) => m.id !== context.optimisticAssistantId)
            .map((m) =>
              m.id === context.optimisticUserId
                ? { ...m, status: 'failed' as const }
                : m,
            );
          qc.setQueryData<AssistantMessageView[]>(
            messagesKey(sessionId),
            marked,
          );
        }
      }
    },
    onSettled: (_data, error, { sessionId }) => {
      // On success, onSuccess already set the query data directly.
      // Only invalidate on error so the server state can be refetched.
      if (error) {
        qc.invalidateQueries({ queryKey: messagesKey(sessionId) });
        qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
      }
    },
  });
}

export function useCancelRun() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      turnId,
    }: {
      sessionId: string;
      turnId: string;
    }) => api.cancelRun(sessionId, turnId),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: messagesKey(sessionId) });
    },
  });
}

export function useRetryStructuredExtraction() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      turnId,
    }: {
      sessionId: string;
      turnId: string;
    }) => api.retryStructuredExtraction(sessionId, turnId),
    onSuccess: (_turn, { sessionId }) => {
      qc.invalidateQueries({ queryKey: messagesKey(sessionId) });
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

// ── Conclusion Hooks ──

export function useConclusions(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: conclusionsKey(sessionId!),
    queryFn: () => api.listConclusions(sessionId!),
    enabled: !!sessionId,
  });
}

export function useConfirmConclusion() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      itemId,
      expectedRowVersion,
    }: {
      sessionId: string;
      itemId: string;
      expectedRowVersion: number;
    }) => api.confirmConclusion(sessionId, itemId, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
      qc.invalidateQueries({ queryKey: readinessKey(sessionId) });
    },
  });
}

export function useEditConclusion() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      itemId,
      content,
      expectedRowVersion,
    }: {
      sessionId: string;
      itemId: string;
      content: string;
      expectedRowVersion: number;
    }) => api.editConclusion(sessionId, itemId, content, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useDiscardConclusion() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      itemId,
      expectedRowVersion,
    }: {
      sessionId: string;
      itemId: string;
      expectedRowVersion: number;
    }) => api.discardConclusion(sessionId, itemId, expectedRowVersion),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useRevisions(
  sessionId: string | undefined,
  itemId: string | undefined,
) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: revisionsKey(sessionId!, itemId!),
    queryFn: () => api.listRevisions(sessionId!, itemId!),
    enabled: !!sessionId && !!itemId,
  });
}

export function useAdoptRevision() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      itemId,
      revisionId,
      expectedRowVersion,
    }: {
      sessionId: string;
      itemId: string;
      revisionId: string;
      expectedRowVersion: number;
    }) =>
      api.adoptRevision(sessionId, itemId, revisionId, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useRejectRevision() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      itemId,
      revisionId,
    }: {
      sessionId: string;
      itemId: string;
      revisionId: string;
    }) => api.rejectRevision(sessionId, itemId, revisionId),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

export function useResolveClarification() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      itemId,
      resolution,
      expectedRowVersion,
    }: {
      sessionId: string;
      itemId: string;
      resolution: string;
      expectedRowVersion: number;
    }) =>
      api.resolveClarification(sessionId, itemId, resolution, expectedRowVersion),
    onSuccess: (_item, { sessionId }) => {
      qc.invalidateQueries({ queryKey: conclusionsKey(sessionId) });
    },
  });
}

// ── Context Hooks ──

export function useContextSelections(sessionId: string | undefined) {
  const api = useBrainstormApi();
  return useQuery({
    queryKey: contextSelectionsKey(sessionId!),
    queryFn: () => api.listContextSelections(sessionId!),
    enabled: !!sessionId,
  });
}

export function useAddContextSelection() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      contextType,
      resourceId,
    }: {
      sessionId: string;
      contextType: 'document_version' | 'requirement_version';
      resourceId: string;
    }) => api.addContextSelection(sessionId, { contextType, resourceId }),
    onSuccess: (_sel, { sessionId }) => {
      qc.invalidateQueries({ queryKey: contextSelectionsKey(sessionId) });
    },
  });
}

export function useRemoveContextSelection() {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      sessionId,
      selectionId,
    }: {
      sessionId: string;
      selectionId: string;
    }) => api.removeContextSelection(sessionId, selectionId),
    onSuccess: (_data, { sessionId }) => {
      qc.invalidateQueries({ queryKey: contextSelectionsKey(sessionId) });
    },
  });
}

// ── Composite Hook: ensure active session + send ──

import { useState, useCallback } from 'react';

interface UseEnsureSessionResult {
  ensureAndSend: (message: string) => Promise<void>;
  isCreating: boolean;
  isSending: boolean;
  error: string | null;
  createdSessionId: string | null;
}

/**
 * Welcoming page flow: creates a temporary session if none exists,
 * then sends the message. Preserves user input on failure.
 */
export function useEnsureSession(): UseEnsureSessionResult {
  const api = useBrainstormApi();
  const qc = useQueryClient();
  const [isCreating, setIsCreating] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdSessionId, setCreatedSessionId] = useState<string | null>(null);

  const ensureAndSend = useCallback(
    async (message: string) => {
      setError(null);
      setIsCreating(true);
      try {
        const session = await api.createTemporarySession();
        qc.invalidateQueries({ queryKey: SESSIONS_ROOT });
        qc.setQueryData(sessionKey(session.id), session);
        setCreatedSessionId(session.id);
        setIsCreating(false);

        // ── Optimistic: 在 sendTurn 前插入乐观消息 ──
        await qc.cancelQueries({ queryKey: messagesKey(session.id) });
        const previousMessages = qc.getQueryData<AssistantMessageView[]>(
          messagesKey(session.id),
        );
        const ts = Date.now();
        const optimisticUserId = `client-${ts}-${Math.random().toString(36).slice(2, 9)}`;
        const optimisticAssistantId = `client-loading-${ts}-${Math.random().toString(36).slice(2, 9)}`;

        const optimisticUser: AssistantMessageView = {
          id: optimisticUserId,
          sessionId: session.id,
          role: 'user',
          content: message,
          status: 'complete',
          structuredExtractionStatus: null,
          turnContextNote: null,
          createdAt: new Date().toISOString(),
        };
        const optimisticAssistant: AssistantMessageView = {
          id: optimisticAssistantId,
          sessionId: session.id,
          role: 'assistant',
          content: '',
          status: 'complete',
          structuredExtractionStatus: null,
          turnContextNote: null,
          createdAt: new Date().toISOString(),
        };
        qc.setQueryData<AssistantMessageView[]>(messagesKey(session.id), [
          ...(previousMessages || []),
          optimisticUser,
          optimisticAssistant,
        ]);

        setIsSending(true);
        try {
          const result = await api.sendTurn(session.id, message);
          if (result.status === 'failed') {
            throw new Error('AI 请求失败，请重试');
          }
          // 用真实消息替换乐观条目
          const current =
            qc.getQueryData<AssistantMessageView[]>(
              messagesKey(session.id),
            ) || [];
          const filtered = current.filter(
            (m) =>
              m.id !== optimisticUserId && m.id !== optimisticAssistantId,
          );
          const realMessages: AssistantMessageView[] = [];
          if (result.userMessage) realMessages.push(result.userMessage);
          if (result.assistantMessage)
            realMessages.push(result.assistantMessage);
          qc.setQueryData<AssistantMessageView[]>(messagesKey(session.id), [
            ...filtered,
            ...realMessages,
          ]);
          qc.invalidateQueries({ queryKey: messagesKey(session.id) });
          qc.invalidateQueries({ queryKey: conclusionsKey(session.id) });
        } catch (sendError) {
          // 保留用户消息，移除 AI loading，标记失败
          const current =
            qc.getQueryData<AssistantMessageView[]>(
              messagesKey(session.id),
            ) || [];
          const marked = current
            .filter((m) => m.id !== optimisticAssistantId)
            .map((m) =>
              m.id === optimisticUserId
                ? { ...m, status: 'failed' as const }
                : m,
            );
          qc.setQueryData<AssistantMessageView[]>(
            messagesKey(session.id),
            marked,
          );
          throw sendError;
        } finally {
          setIsSending(false);
        }
      } catch (e) {
        setIsCreating(false);
        setIsSending(false);
        const msg =
          e instanceof Error ? e.message : '创建会话失败，请重试';
        setError(msg);
        throw e;
      }
    },
    [api, qc],
  );

  return { ensureAndSend, isCreating, isSending, error, createdSessionId };
}
