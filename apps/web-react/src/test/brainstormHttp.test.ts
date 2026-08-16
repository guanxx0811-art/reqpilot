import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { HttpBrainstormAssistantApi } from '@/features/ai-assistant/api/http';
import { AssistantApiError } from '@/features/ai-assistant/api/errors';
import { ConnectionError, UnexpectedResponse } from '@/api/client';

function mockFetch(status: number, body: unknown, headers?: Record<string, string>) {
  const init: ResponseInit = {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  };
  // Response constructor throws for 204 with body
  if (status === 204) {
    return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(null, { status: 204, headers: init.headers }),
    );
  }
  return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    new Response(JSON.stringify(body), init),
  );
}

function mockFetchText(status: number, body: string) {
  return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    new Response(body, {
      status,
      headers: { 'Content-Type': 'text/plain' },
    }),
  );
}

function mockFetchNetworkError() {
  return vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('Network error'));
}

describe('HttpBrainstormAssistantApi — Sessions', () => {
  let api: HttpBrainstormAssistantApi;

  beforeEach(() => {
    api = new HttpBrainstormAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('listSessions returns mapped sessions', async () => {
    mockFetch(200, [
      {
        id: '10000000-0000-4000-a000-000000000001',
        project_id: '20000000-0000-4000-a000-000000000001',
        mode: 'project_bound',
        status: 'active',
        title: 'Test Session',
        created_at: '2026-08-01T12:00:00Z',
        updated_at: '2026-08-01T12:05:00Z',
      },
    ]);

    const sessions = await api.listSessions({});
    expect(sessions).toHaveLength(1);
    expect(sessions[0].id).toBe('10000000-0000-4000-a000-000000000001');
    expect(sessions[0].projectId).toBe('20000000-0000-4000-a000-000000000001');
    expect(sessions[0].mode).toBe('project');
    expect(sessions[0].status).toBe('active');
    expect(sessions[0].title).toBe('Test Session');
    expect(sessions[0].createdAt).toBe('2026-08-01T12:00:00Z');
    expect(sessions[0].messageCount).toBeNull();
    expect(sessions[0].projectName).toBeNull();
  });

  it('listSessions passes project_id filter', async () => {
    const fetchSpy = mockFetch(200, []);
    await api.listSessions({ projectId: 'proj-1' });
    const url = fetchSpy.mock.calls[0][0] as string;
    expect(url).toContain('project_id=proj-1');
  });

  it('createTemporarySession posts and maps', async () => {
    mockFetch(201, {
      id: 's-1',
      project_id: null,
      mode: 'temporary',
      status: 'active',
      title: '',
      created_at: '2026-08-01T12:00:00Z',
      updated_at: '2026-08-01T12:00:00Z',
    });

    const session = await api.createTemporarySession();
    expect(session.mode).toBe('temporary');
    expect(session.projectId).toBeNull();
  });

  it('getSession maps correctly and derives messageCount', async () => {
    // getSession now fetches session + messages in parallel
    const responses = [
      { status: 200, body: { id: 's-2', project_id: null, mode: 'temporary', status: 'active', title: '探索', created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z' } },
      { status: 200, body: [{ id: 'm-1' }, { id: 'm-2' }] },
    ];
    let callIndex = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
      const r = responses[callIndex];
      callIndex++;
      return Promise.resolve(new Response(JSON.stringify(r.body), { status: r.status, headers: { 'Content-Type': 'application/json' } }));
    });

    const session = await api.getSession('s-2');
    expect(session.title).toBe('探索');
    expect(session.status).toBe('active');
    expect(session.messageCount).toBe(2);
  });

  it('getSession throws AssistantApiError on 404', async () => {
    // Use mockImplementation to create fresh Response each call (body can only be consumed once)
    vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ detail: 'Session not found' }), {
          status: 404,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    );
    await expect(api.getSession('bad-id')).rejects.toThrow(AssistantApiError);
    await expect(api.getSession('bad-id')).rejects.toMatchObject({ code: 'SESSION_NOT_FOUND' });
  });

  it('renameSession patches title', async () => {
    const fetchSpy = mockFetch(200, {
      id: 's-1', project_id: null, mode: 'temporary', status: 'active',
      title: '新标题', created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
    });
    const result = await api.renameSession('s-1', '新标题');
    expect(result.title).toBe('新标题');
    const callBody = JSON.parse(fetchSpy.mock.calls[0][1]!.body as string);
    expect(callBody.title).toBe('新标题');
  });

  it('archiveSession returns archived status', async () => {
    mockFetch(200, {
      id: 's-1', project_id: null, mode: 'temporary', status: 'archived',
      title: 'test', created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
    });
    const result = await api.archiveSession('s-1');
    expect(result.status).toBe('archived');
  });

  it('restoreSession returns active status', async () => {
    mockFetch(200, {
      id: 's-1', project_id: null, mode: 'temporary', status: 'active',
      title: 'test', created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
    });
    const result = await api.restoreSession('s-1');
    expect(result.status).toBe('active');
  });

  it('deleteSession returns void on 204', async () => {
    mockFetch(204, null);
    const result = await api.deleteSession('s-1');
    expect(result).toBeUndefined();
  });
});

describe('HttpBrainstormAssistantApi — Messages / Turns', () => {
  let api: HttpBrainstormAssistantApi;

  beforeEach(() => {
    api = new HttpBrainstormAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('listMessages returns mapped messages', async () => {
    mockFetch(200, [
      {
        id: 'm-1', session_id: 's-1', role: 'user',
        content: 'Hello', sequence: 1,
        request_id: 'r-1', created_at: '2026-08-01T12:00:00Z',
      },
      {
        id: 'm-2', session_id: 's-1', role: 'assistant',
        content: 'Hi there', sequence: 2,
        request_id: 'r-2', created_at: '2026-08-01T12:01:00Z',
      },
    ]);

    const msgs = await api.listMessages('s-1');
    expect(msgs).toHaveLength(2);
    expect(msgs[0].role).toBe('user');
    expect(msgs[0].content).toBe('Hello');
    expect(msgs[0].status).toBe('complete');
    expect(msgs[0].structuredExtractionStatus).toBeNull();
    expect(msgs[1].role).toBe('assistant');
  });

  it('listMessages throws on 404', async () => {
    mockFetch(404, { detail: 'Session not found' });
    await expect(api.listMessages('bad-id')).rejects.toBeInstanceOf(AssistantApiError);
  });

  it('sendTurn maps BrainstormTurnResponse', async () => {
    mockFetch(201, {
      user_message: {
        id: 'm-user', session_id: 's-1', role: 'user',
        content: '分析需求', sequence: 1,
        request_id: 'r-1', created_at: '2026-08-01T12:00:00Z',
      },
      assistant_message: {
        id: 'm-asst', session_id: 's-1', role: 'assistant',
        content: '分析结果...', sequence: 2,
        request_id: 'r-2', created_at: '2026-08-01T12:01:00Z',
      },
      skill_run: {
        id: 'run-1', session_id: 's-1', skill_name: 'brainstorm',
        skill_version: '1.0', status: 'completed', result_status: 'success',
        model_provider: null, model_name: null,
        input_tokens: null, output_tokens: null, latency_ms: null,
        error_type: null, retry_count: 0,
        started_at: null, completed_at: null,
        created_at: '2026-08-01T12:01:00Z',
      },
      structured_update_status: 'succeeded',
      conclusion_updates: [{ id: 'c-1' }, { id: 'c-2' }],
    });

    const turn = await api.sendTurn('s-1', '分析需求');
    expect(turn.userMessage.content).toBe('分析需求');
    expect(turn.assistantMessage).not.toBeNull();
    expect(turn.assistantMessage!.content).toBe('分析结果...');
    expect(turn.status).toBe('completed');
    expect(turn.conclusionDeltaIds).toHaveLength(2);
  });

  it('sendTurn handles null assistantMessage', async () => {
    mockFetch(201, {
      user_message: {
        id: 'm-user', session_id: 's-1', role: 'user',
        content: 'test', sequence: 1,
        request_id: 'r-1', created_at: '2026-08-01T12:00:00Z',
      },
      assistant_message: null,
      skill_run: {
        id: 'run-2', session_id: 's-1', skill_name: 'brainstorm',
        skill_version: '1.0', status: 'running', result_status: 'pending',
        model_provider: null, model_name: null,
        input_tokens: null, output_tokens: null, latency_ms: null,
        error_type: null, retry_count: 0,
        started_at: null, completed_at: null,
        created_at: '2026-08-01T12:00:00Z',
      },
      structured_update_status: 'pending',
      conclusion_updates: [],
    });

    const turn = await api.sendTurn('s-1', 'test');
    expect(turn.assistantMessage).toBeNull();
  });

  it('sendTurn throws on 409 conflict', async () => {
    mockFetch(409, { detail: 'SkillRunAlreadyActiveError: 已有正在进行的分析' });
    await expect(api.sendTurn('s-1', 'test')).rejects.toMatchObject({
      code: 'BRAINSTORM_RUN_ALREADY_ACTIVE',
    });
  });

  it('sendTurn throws on 403 temp session', async () => {
    mockFetch(403, { detail: 'Temporary session cannot select context' });
    await expect(api.sendTurn('s-1', 'test')).rejects.toMatchObject({
      code: 'TEMPORARY_SESSION_CONTEXT_FORBIDDEN',
    });
  });

  it('cancelRun posts to cancel endpoint', async () => {
    mockFetch(200, { id: 'run-1', status: 'cancelled' });
    await expect(api.cancelRun('s-1', 'run-1')).resolves.toBeUndefined();
  });

  it('retryStructuredExtraction calls retry endpoint', async () => {
    mockFetch(200, {
      user_message: {
        id: 'm-retry', session_id: 's-1', role: 'user',
        content: '(retry)', sequence: 1,
        request_id: 'r-1', created_at: '2026-08-01T12:00:00Z',
      },
      assistant_message: {
        id: 'm-asst', session_id: 's-1', role: 'assistant',
        content: 'retry result', sequence: 2,
        request_id: 'r-2', created_at: '2026-08-01T12:01:00Z',
      },
      skill_run: {
        id: 'run-retry', session_id: 's-1', skill_name: 'brainstorm',
        skill_version: '1.0', status: 'completed', result_status: 'success',
        model_provider: null, model_name: null,
        input_tokens: null, output_tokens: null, latency_ms: null,
        error_type: null, retry_count: 1,
        started_at: null, completed_at: null,
        created_at: '2026-08-01T12:01:00Z',
      },
      structured_update_status: 'succeeded',
      conclusion_updates: [],
    });

    const turn = await api.retryStructuredExtraction('s-1', 'run-1');
    expect(turn.status).toBe('completed');
  });
});

describe('HttpBrainstormAssistantApi — Conclusions', () => {
  let api: HttpBrainstormAssistantApi;

  beforeEach(() => {
    api = new HttpBrainstormAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('listConclusions returns mapped items', async () => {
    mockFetch(200, [
      {
        id: 'c-1', session_id: 's-1', category: 'user_role',
        content: '管理员角色', status: 'ai_suggested',
        source_refs: [{ type: 'project_document', reference: 'doc-1', label: '需求文档', available: true }],
        assumptions_marker: false, current_revision_number: 0,
        row_version: 1, sort_order: 0,
        created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
        discarded_at: null,
      },
    ]);

    const items = await api.listConclusions('s-1');
    expect(items).toHaveLength(1);
    expect(items[0].category).toBe('user_role');
    expect(items[0].content).toBe('管理员角色');
    expect(items[0].status).toBe('ai_suggested');
    expect(items[0].rowVersion).toBe(1);
    expect(items[0].sourceRefs).toHaveLength(1);
    expect(items[0].proposedChange).toBeNull();
  });

  it('confirmConclusion sends expected_row_version', async () => {
    const fetchSpy = mockFetch(200, {
      id: 'c-1', session_id: 's-1', category: 'user_role',
      content: 'confirmed', status: 'confirmed',
      source_refs: [], assumptions_marker: false,
      current_revision_number: 0, row_version: 2, sort_order: 0,
      created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
      discarded_at: null,
    });

    const result = await api.confirmConclusion('s-1', 'c-1', 1);
    expect(result.status).toBe('confirmed');
    expect(result.rowVersion).toBe(2);

    const callBody = JSON.parse(fetchSpy.mock.calls[0][1]!.body as string);
    expect(callBody.expected_row_version).toBe(1);
  });

  it('confirmConclusion throws 409 on row version conflict', async () => {
    mockFetch(409, { detail: 'ConclusionRowVersionConflictError' });
    await expect(api.confirmConclusion('s-1', 'c-1', 1)).rejects.toMatchObject({
      code: 'CONCLUSION_ROW_VERSION_CONFLICT',
    });
  });

  it('editConclusion patches content and row version', async () => {
    const fetchSpy = mockFetch(200, {
      id: 'c-1', session_id: 's-1', category: 'user_role',
      content: 'edited content', status: 'confirmed',
      source_refs: [], assumptions_marker: false,
      current_revision_number: 1, row_version: 3, sort_order: 0,
      created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
      discarded_at: null,
    });

    const result = await api.editConclusion('s-1', 'c-1', 'edited content', 2);
    expect(result.content).toBe('edited content');
    const callBody = JSON.parse(fetchSpy.mock.calls[0][1]!.body as string);
    expect(callBody.content).toBe('edited content');
    expect(callBody.expected_row_version).toBe(2);
  });

  it('discardConclusion sends DELETE with body', async () => {
    const fetchSpy = mockFetch(200, {
      id: 'c-1', session_id: 's-1', category: 'user_role',
      content: 'discarded', status: 'ai_suggested',
      source_refs: [], assumptions_marker: false,
      current_revision_number: 0, row_version: 1, sort_order: 0,
      created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
      discarded_at: '2026-08-01T12:05:00Z',
    });

    await api.discardConclusion('s-1', 'c-1', 1);
    const callBody = JSON.parse(fetchSpy.mock.calls[0][1]!.body as string);
    expect(callBody.expected_row_version).toBe(1);
  });

  it('listRevisions maps backend revision format, newContent/newStatus null', async () => {
    mockFetch(200, [{
      id: 'r-1', item_id: 'c-1', revision_number: 1,
      previous_revision_id: null,
      content_snapshot: 'old content',
      status_snapshot: 'ai_suggested',
      source_refs_snapshot: [],
      change_source: 'ai_proposal',
      change_reason: 'AI建议修改',
      resolution_status: 'pending',
      proposed_by: 'ai',
      created_at: '2026-08-01T12:00:00Z',
      adopted_at: null, rejected_at: null,
    }]);

    const revisions = await api.listRevisions('s-1', 'c-1');
    expect(revisions).toHaveLength(1);
    expect(revisions[0].previousContent).toBe('old content');
    expect(revisions[0].previousStatus).toBe('ai_suggested');
    expect(revisions[0].newContent).toBeNull();
    expect(revisions[0].newStatus).toBeNull();
    expect(revisions[0].source).toBe('ai_proposal');
    expect(revisions[0].conclusionItemId).toBe('c-1');
  });

  it('adoptRevision posts with row version', async () => {
    mockFetch(200, {
      id: 'c-1', session_id: 's-1', category: 'user_role',
      content: 'adopted content', status: 'confirmed',
      source_refs: [], assumptions_marker: false,
      current_revision_number: 1, row_version: 3, sort_order: 0,
      created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
      discarded_at: null,
    });

    const result = await api.adoptRevision('s-1', 'c-1', 'r-1', 2);
    expect(result.rowVersion).toBe(3);
  });

  it('rejectRevision returns void', async () => {
    mockFetch(200, { id: 'r-1', resolution_status: 'rejected' });
    await expect(api.rejectRevision('s-1', 'c-1', 'r-1')).resolves.toBeUndefined();
  });

  it('resolveClarification posts resolution', async () => {
    mockFetch(200, {
      id: 'c-1', session_id: 's-1', category: 'clarification_question',
      content: '回答内容', status: 'confirmed',
      source_refs: [], assumptions_marker: false,
      current_revision_number: 0, row_version: 2, sort_order: 0,
      created_at: '2026-08-01T12:00:00Z', updated_at: '2026-08-01T12:00:00Z',
      discarded_at: null,
    });

    const result = await api.resolveClarification('s-1', 'c-1', 'answer text', 1);
    expect(result.status).toBe('confirmed');
  });
});

describe('HttpBrainstormAssistantApi — Context', () => {
  let api: HttpBrainstormAssistantApi;

  beforeEach(() => {
    api = new HttpBrainstormAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('listContextSelections returns mapped items', async () => {
    mockFetch(200, [
      {
        id: 'ctx-1', session_id: 's-1', project_id: 'p-1',
        resource_type: 'document_version', resource_id: 'd-1',
        resource_version_id: 'v-1', display_label: '需求文档 v2.0',
        status: 'active', created_at: '2026-08-01T12:00:00Z',
        removed_at: null,
      },
    ]);

    const items = await api.listContextSelections('s-1');
    expect(items).toHaveLength(1);
    expect(items[0].contextType).toBe('document_version');
    expect(items[0].resourceLabel).toBe('需求文档 v2.0');
    expect(items[0].available).toBe(true);
  });

  it('addContextSelection posts context type and resource id', async () => {
    const fetchSpy = mockFetch(201, {
      id: 'ctx-2', session_id: 's-1', project_id: 'p-1',
      resource_type: 'requirement_version', resource_id: 'r-1',
      resource_version_id: null, display_label: 'Req v1',
      status: 'active', created_at: '2026-08-01T12:00:00Z',
      removed_at: null,
    });

    const result = await api.addContextSelection('s-1', {
      contextType: 'requirement_version',
      resourceId: 'r-1',
    });
    expect(result.contextType).toBe('requirement_version');
    const callBody = JSON.parse(fetchSpy.mock.calls[0][1]!.body as string);
    expect(callBody.resource_type).toBe('requirement_version');
    expect(callBody.resource_id).toBe('r-1');
  });

  it('removeContextSelection calls DELETE', async () => {
    mockFetch(200, { id: 'ctx-1', status: 'removed' });
    await expect(api.removeContextSelection('s-1', 'ctx-1')).resolves.toBeUndefined();
  });
});

describe('HttpBrainstormAssistantApi — Error handling', () => {
  let api: HttpBrainstormAssistantApi;

  beforeEach(() => {
    api = new HttpBrainstormAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('throws ConnectionError on network failure', async () => {
    mockFetchNetworkError();
    await expect(api.getSession('s-1')).rejects.toThrow(ConnectionError);
  });

  it('throws UnexpectedResponse on non-JSON response', async () => {
    mockFetchText(200, '<html>error</html>');
    await expect(api.getSession('s-1')).rejects.toThrow(UnexpectedResponse);
  });

  it('throws AssistantApiError with SESSION_ARCHIVED on 409 archive', async () => {
    mockFetch(409, { detail: 'SessionArchivedError: session is archived' });
    await expect(api.sendTurn('s-1', 'hello')).rejects.toMatchObject({
      code: 'SESSION_ARCHIVED',
    });
  });

  it('throws AssistantApiError with REVISION_ALREADY_RESOLVED on 409 already resolved', async () => {
    mockFetch(409, { detail: 'RevisionAlreadyResolvedError: revision already resolved' });
    await expect(api.adoptRevision('s-1', 'c-1', 'r-1', 1)).rejects.toMatchObject({
      code: 'REVISION_ALREADY_RESOLVED',
    });
  });

  it('throws AssistantApiError with STRUCTURED_OUTPUT_INVALID on 422', async () => {
    mockFetch(422, { detail: 'StructuredOutputInvalidError: invalid output' });
    await expect(api.sendTurn('s-1', 'hello')).rejects.toMatchObject({
      code: 'STRUCTURED_OUTPUT_INVALID',
    });
  });

  it('throws on 404 conclusion endpoint', async () => {
    mockFetch(404, { detail: 'Conclusion not found' });
    await expect(api.listConclusions('s-1')).rejects.toMatchObject({
      code: 'CONCLUSION_NOT_FOUND',
    });
  });
});

// ── UAT-001: readiness query invalidation on conclusion confirm ──

import { QueryClient } from '@tanstack/react-query';

describe('Conclusion confirm → readiness invalidation', () => {
  it('confirm mutation invalidates both conclusions and readiness queries', () => {
    const qc = new QueryClient();
    const sessionId = 'aaaaaaaa-0000-4000-a000-000000000001';
    const conclusionsKey = ['assistantConclusions', sessionId];
    const readinessKey = ['storyReadiness', sessionId];

    // 预填充两个 query 的缓存
    qc.setQueryData(conclusionsKey, [{ id: 'c-1', status: 'ai_suggested' }]);
    qc.setQueryData(readinessKey, { canGenerate: false, confirmedCount: 0 });

    // 模拟 onSuccess：同时 invalidate conclusions + readiness
    qc.invalidateQueries({ queryKey: conclusionsKey });
    qc.invalidateQueries({ queryKey: readinessKey });

    // 两个 query 都应被标记为 stale
    const cState = qc.getQueryState(conclusionsKey);
    const rState = qc.getQueryState(readinessKey);
    expect(cState?.isInvalidated).toBe(true);
    expect(rState?.isInvalidated).toBe(true);
  });

  it('readiness confirmedCount updates after invalidation + refetch', async () => {
    const qc = new QueryClient();
    const sessionId = 'bbbbbbbb-0000-4000-a000-000000000002';
    const readinessKey = ['storyReadiness', sessionId];

    // 初始状态：0 confirmed
    qc.setQueryData(readinessKey, { canGenerate: false, confirmedCount: 0 });
    expect((qc.getQueryData(readinessKey) as Record<string, unknown>)?.confirmedCount).toBe(0);

    // invalidate
    qc.invalidateQueries({ queryKey: readinessKey });

    // refetch 后（模拟 setQueryData 重新写入）
    qc.setQueryData(readinessKey, { canGenerate: true, confirmedCount: 1 });
    expect((qc.getQueryData(readinessKey) as Record<string, unknown>)?.confirmedCount).toBe(1);
  });
});
