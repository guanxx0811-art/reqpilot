/** BrainstormAssistantApi HTTP Adapter — 真实后端集成 */

import { v4 as uuidv4 } from 'uuid';
import { ApiError, ConnectionError, UnexpectedResponse, apiClient } from '@/api/client';
import type { BrainstormAssistantApi } from './interface';
import type {
  AssistantSessionView,
  AssistantMessageView,
  ConclusionItemView,
  ConclusionRevisionView,
  ContextSelectionView,
  BrainstormTurnView,
  SemanticErrorCode,
} from '../schemas';
import { mapKeysToCamel } from './dto-mapper';
import { AssistantApiError } from './errors';

// ── Error mapping ──

function mapBrainstormHttpError(status: number, detail?: string): SemanticErrorCode {
  const d = (detail ?? '').toLowerCase();
  if (status === 404) {
    if (d.includes('session')) return 'SESSION_NOT_FOUND';
    if (d.includes('conclusion')) return 'CONCLUSION_NOT_FOUND';
    if (d.includes('revision')) return 'CONCLUSION_NOT_FOUND';
    if (d.includes('context')) return 'CONTEXT_RESOURCE_NOT_FOUND';
    return 'SESSION_NOT_FOUND';
  }
  if (status === 409) {
    if (d.includes('archived')) return 'SESSION_ARCHIVED';
    if (d.includes('row_version') || d.includes('row version')) return 'CONCLUSION_ROW_VERSION_CONFLICT';
    if (d.includes('already resolved') || d.includes('revision')) return 'REVISION_ALREADY_RESOLVED';
    if (d.includes('already bound') || d.includes('project')) return 'SESSION_PROJECT_MISMATCH';
    if (d.includes('active') || d.includes('already active')) return 'BRAINSTORM_RUN_ALREADY_ACTIVE';
    return 'CONCLUSION_ROW_VERSION_CONFLICT';
  }
  if (status === 422) {
    if (d.includes('structured')) return 'STRUCTURED_OUTPUT_INVALID';
    if (d.includes('project mismatch')) return 'CONTEXT_RESOURCE_PROJECT_MISMATCH';
    return 'STRUCTURED_OUTPUT_INVALID';
  }
  if (status === 403) {
    return 'TEMPORARY_SESSION_CONTEXT_FORBIDDEN';
  }
  return 'SESSION_NOT_FOUND';
}

function throwBrainstormError(status: number, detail?: string): never {
  const code = mapBrainstormHttpError(status, detail);
  throw new AssistantApiError(code, detail ?? `HTTP ${status}`, undefined);
}

/** 统一错误处理：透传 ConnectionError/UnexpectedResponse，仅将 HTTP ApiError 映射为 AssistantApiError */
function handleBrainstormError(e: unknown): never {
  if (e instanceof ConnectionError || e instanceof UnexpectedResponse) throw e;
  if (e instanceof ApiError) throwBrainstormError(e.httpStatus, e.detail);
  throw e;
}

// ── DTO mappers ──

function mapSession(raw: Record<string, unknown>): AssistantSessionView {
  const s = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(s.id ?? ''),
    title: String(s.title ?? ''),
    mode: (s.mode as string) === 'project' ? 'project' : 'temporary',
    projectId: s.projectId ? String(s.projectId) : null,
    projectName: (s.projectName as string) ?? null,
    status: (s.status as string) === 'archived' ? 'archived' : 'active',
    messageCount: typeof s.messageCount === 'number' ? s.messageCount : 0,
    createdAt: String(s.createdAt ?? new Date().toISOString()),
    updatedAt: String(s.updatedAt ?? new Date().toISOString()),
  };
}

function mapMessage(raw: Record<string, unknown>): AssistantMessageView {
  const m = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(m.id ?? ''),
    sessionId: String(m.sessionId ?? ''),
    role: ['user', 'assistant', 'system'].includes(m.role as string)
      ? (m.role as 'user' | 'assistant' | 'system')
      : 'user',
    content: String(m.content ?? ''),
    status: 'complete',
    structuredExtractionStatus: null,
    turnContextNote: null,
    createdAt: String(m.createdAt ?? new Date().toISOString()),
  };
}

function mapSourceRef(raw: Record<string, unknown>): {
  type: 'user_message' | 'project_document' | 'requirement_version' | 'ai_inference';
  reference: string;
  label: string;
  available: boolean;
} {
  return {
    type: (raw.type as string) === 'project_document' ? 'project_document'
      : (raw.type as string) === 'requirement_version' ? 'requirement_version'
      : (raw.type as string) === 'user_message' ? 'user_message'
      : 'ai_inference',
    reference: String(raw.reference ?? raw.id ?? ''),
    label: String(raw.label ?? raw.display_label ?? raw.reference ?? ''),
    available: raw.available !== false,
  };
}

function mapConclusion(raw: Record<string, unknown>): ConclusionItemView {
  const c = mapKeysToCamel<Record<string, unknown>>(raw);
  const sourceRefsRaw = (Array.isArray(c.sourceRefs) ? c.sourceRefs : []) as Array<Record<string, unknown>>;
  return {
    id: String(c.id ?? ''),
    sessionId: String(c.sessionId ?? ''),
    category: String(c.category ?? 'business_rule') as ConclusionItemView['category'],
    content: String(c.content ?? ''),
    status: String(c.status ?? 'ai_suggested') as ConclusionItemView['status'],
    rowVersion: typeof c.rowVersion === 'number' ? c.rowVersion : 1,
    proposedChange: null,
    sourceRefs: sourceRefsRaw.map(mapSourceRef),
    createdAt: String(c.createdAt ?? new Date().toISOString()),
    updatedAt: String(c.updatedAt ?? new Date().toISOString()),
  };
}

function mapRevision(
  raw: Record<string, unknown>,
  overrides?: { newContent?: string; newStatus?: ConclusionRevisionView['newStatus'] },
): ConclusionRevisionView {
  const r = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(r.id ?? ''),
    conclusionItemId: String(r.conclusionItemId ?? r.itemId ?? ''),
    previousContent: String(r.previousContent ?? r.contentSnapshot ?? ''),
    previousStatus: String(r.previousStatus ?? r.statusSnapshot ?? 'ai_suggested') as ConclusionRevisionView['previousStatus'],
    newContent: overrides?.newContent ?? '',
    newStatus: overrides?.newStatus ?? (String(r.statusSnapshot ?? 'ai_suggested') as ConclusionRevisionView['newStatus']),
    source: String(r.source ?? r.changeSource ?? 'ai_proposal') as ConclusionRevisionView['source'],
    createdAt: String(r.createdAt ?? new Date().toISOString()),
  };
}

function mapContextSelection(raw: Record<string, unknown>): ContextSelectionView {
  const cs = mapKeysToCamel<Record<string, unknown>>(raw);
  const status = String(cs.status ?? 'active');
  return {
    id: String(cs.id ?? ''),
    sessionId: String(cs.sessionId ?? ''),
    contextType: (cs.contextType ?? cs.resourceType ?? 'document_version') as 'document_version' | 'requirement_version',
    resourceId: String(cs.resourceId ?? ''),
    resourceLabel: String(cs.resourceLabel ?? cs.displayLabel ?? ''),
    isDefault: cs.isDefault === true,
    isTempAdded: status === 'temp_added',
    isTempExcluded: status === 'temp_excluded',
    available: status === 'active',
  };
}

// ── Implementation ──

export class HttpBrainstormAssistantApi implements BrainstormAssistantApi {
  private basePath = '/brainstorm';

  // ── Sessions ──

  async listSessions(params: { projectId?: string; search?: string }): Promise<AssistantSessionView[]> {
    const qs = new URLSearchParams();
    if (params.projectId) qs.set('project_id', params.projectId);
    const path = `${this.basePath}/sessions${qs.toString() ? `?${qs.toString()}` : ''}`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      return (raw as Array<Record<string, unknown>>).map(mapSession);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async createTemporarySession(): Promise<AssistantSessionView> {
    const path = `${this.basePath}/sessions`;
    try {
      const raw = await apiClient.post<unknown>(path, {});
      return mapSession(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async getSession(sessionId: string): Promise<AssistantSessionView> {
    const path = `${this.basePath}/sessions/${sessionId}`;
    try {
      const [raw, msgsRaw] = await Promise.all([
        apiClient.get<unknown>(path),
        apiClient.get<unknown[]>(`${this.basePath}/sessions/${sessionId}/messages`).catch(() => []),
      ]);
      const session = mapSession(raw as Record<string, unknown>);
      return {
        ...session,
        messageCount: Array.isArray(msgsRaw) ? msgsRaw.length : 0,
      };
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async renameSession(sessionId: string, title: string): Promise<AssistantSessionView> {
    const path = `${this.basePath}/sessions/${sessionId}`;
    try {
      const raw = await apiClient.patch<unknown>(path, { title });
      return mapSession(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async archiveSession(sessionId: string): Promise<AssistantSessionView> {
    const path = `${this.basePath}/sessions/${sessionId}/archive`;
    try {
      const raw = await apiClient.post<unknown>(path);
      return mapSession(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async restoreSession(sessionId: string): Promise<AssistantSessionView> {
    const path = `${this.basePath}/sessions/${sessionId}/restore`;
    try {
      const raw = await apiClient.post<unknown>(path);
      return mapSession(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async deleteSession(sessionId: string): Promise<void> {
    const path = `${this.basePath}/sessions/${sessionId}`;
    try {
      await apiClient.del(path);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  // ── Messages / Turns ──

  async listMessages(sessionId: string): Promise<AssistantMessageView[]> {
    const path = `${this.basePath}/sessions/${sessionId}/messages`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      return (raw as Array<Record<string, unknown>>).map(mapMessage);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async sendTurn(sessionId: string, content: string): Promise<BrainstormTurnView> {
    const path = `${this.basePath}/sessions/${sessionId}/brainstorm-turn`;
    const body = {
      content,
      request_id: uuidv4(),
      generation_intent_id: uuidv4(),
    };
    try {
      const raw = await apiClient.post<Record<string, unknown>>(path, body);
      const r = mapKeysToCamel<Record<string, unknown>>(raw);
      const userMsg = mapMessage((r.userMessage ?? {}) as Record<string, unknown>);
      const assistantMsg = r.assistantMessage
        ? mapMessage(r.assistantMessage as Record<string, unknown>)
        : null;
      const skillRun = r.skillRun as Record<string, unknown> | undefined;
      const conclusionUpdates = (Array.isArray(r.conclusionUpdates) ? r.conclusionUpdates : []) as Array<Record<string, unknown>>;
      const skillStatus = String(skillRun?.status ?? 'completed');
      return {
        id: String(skillRun?.id ?? uuidv4()),
        sessionId,
        userMessage: userMsg,
        assistantMessage: assistantMsg,
        conclusionDeltaIds: conclusionUpdates.map((u) => String(u.id ?? '')),
        status: (['running', 'completed', 'failed', 'cancelled'].includes(skillStatus)
          ? skillStatus
          : 'completed') as BrainstormTurnView['status'],
        createdAt: String(skillRun?.createdAt ?? userMsg.createdAt),
      };
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async cancelRun(sessionId: string, turnId: string): Promise<void> {
    const path = `${this.basePath}/sessions/${sessionId}/skill-runs/${turnId}/cancel`;
    try {
      await apiClient.post(path);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async retryStructuredExtraction(sessionId: string, turnId: string): Promise<BrainstormTurnView> {
    const path = `${this.basePath}/sessions/${sessionId}/skill-runs/${turnId}/retry-structured`;
    const body = {
      request_id: uuidv4(),
      generation_intent_id: uuidv4(),
    };
    try {
      const raw = await apiClient.post<Record<string, unknown>>(path, body);
      const r = mapKeysToCamel<Record<string, unknown>>(raw);
      const userMsg = mapMessage((r.userMessage ?? {}) as Record<string, unknown>);
      const assistantMsg = r.assistantMessage
        ? mapMessage(r.assistantMessage as Record<string, unknown>)
        : null;
      const skillRun = r.skillRun as Record<string, unknown> | undefined;
      const conclusionUpdates = (Array.isArray(r.conclusionUpdates) ? r.conclusionUpdates : []) as Array<Record<string, unknown>>;
      const skillStatus = String(skillRun?.status ?? 'completed');
      return {
        id: String(skillRun?.id ?? uuidv4()),
        sessionId,
        userMessage: userMsg,
        assistantMessage: assistantMsg,
        conclusionDeltaIds: conclusionUpdates.map((u) => String(u.id ?? '')),
        status: (['running', 'completed', 'failed', 'cancelled'].includes(skillStatus)
          ? skillStatus
          : 'completed') as BrainstormTurnView['status'],
        createdAt: String(skillRun?.createdAt ?? userMsg.createdAt),
      };
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  // ── Conclusions ──

  async listConclusions(sessionId: string): Promise<ConclusionItemView[]> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      return (raw as Array<Record<string, unknown>>).map(mapConclusion);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async confirmConclusion(
    sessionId: string,
    itemId: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}/confirm`;
    try {
      const raw = await apiClient.post<unknown>(path, { expected_row_version: expectedRowVersion });
      return mapConclusion(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async editConclusion(
    sessionId: string,
    itemId: string,
    content: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}`;
    try {
      const raw = await apiClient.patch<unknown>(path, {
        content,
        expected_row_version: expectedRowVersion,
      });
      return mapConclusion(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async discardConclusion(
    sessionId: string,
    itemId: string,
    expectedRowVersion: number,
  ): Promise<void> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}`;
    try {
      await apiClient.del(path, { expected_row_version: expectedRowVersion });
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async listRevisions(sessionId: string, itemId: string): Promise<ConclusionRevisionView[]> {
    const revPath = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}/revisions`;
    const itemPath = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}`;
    try {
      const [revsRaw, itemRaw] = await Promise.all([
        apiClient.get<unknown[]>(revPath),
        apiClient.get<unknown>(itemPath).catch(() => null),
      ]);
      const conclusion = itemRaw ? mapConclusion(itemRaw as Record<string, unknown>) : null;
      return (revsRaw as Array<Record<string, unknown>>).map((r) =>
        mapRevision(r, {
          newContent: conclusion?.content,
          newStatus: conclusion?.status,
        }),
      );
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async adoptRevision(
    sessionId: string,
    itemId: string,
    revisionId: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}/revisions/${revisionId}/adopt`;
    try {
      const raw = await apiClient.post<unknown>(path, { expected_row_version: expectedRowVersion });
      return mapConclusion(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async rejectRevision(
    sessionId: string,
    itemId: string,
    revisionId: string,
  ): Promise<void> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}/revisions/${revisionId}/reject`;
    try {
      await apiClient.post(path);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async resolveClarification(
    sessionId: string,
    itemId: string,
    resolution: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    const path = `${this.basePath}/sessions/${sessionId}/conclusions/${itemId}/resolve-clarification`;
    try {
      const raw = await apiClient.post<unknown>(path, {
        resolution_content: resolution,
        expected_row_version: expectedRowVersion,
      });
      return mapConclusion(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  // ── Context ──

  async listContextSelections(sessionId: string): Promise<ContextSelectionView[]> {
    const path = `${this.basePath}/sessions/${sessionId}/context-selections`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      return (raw as Array<Record<string, unknown>>).map(mapContextSelection);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async addContextSelection(
    sessionId: string,
    params: { contextType: 'document_version' | 'requirement_version'; resourceId: string },
  ): Promise<ContextSelectionView> {
    const path = `${this.basePath}/sessions/${sessionId}/context-selections`;
    try {
      const raw = await apiClient.post<unknown>(path, {
        resource_type: params.contextType,
        resource_id: params.resourceId,
      });
      return mapContextSelection(raw as Record<string, unknown>);
    } catch (e) {
      handleBrainstormError(e);
    }
  }

  async removeContextSelection(sessionId: string, selectionId: string): Promise<void> {
    const path = `${this.basePath}/sessions/${sessionId}/context-selections/${selectionId}`;
    try {
      await apiClient.del(path);
    } catch (e) {
      handleBrainstormError(e);
    }
  }
}
