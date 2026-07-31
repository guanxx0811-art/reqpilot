import { describe, it, expect } from 'vitest';
import { createMockBrainstormAssistantApi } from '@/features/ai-assistant/api/mock';
import { AssistantApiError } from '@/features/ai-assistant/api/errors';

describe('Mock adapter (Task 1)', () => {
  it('creates a temporary session with mode=temporary', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    const s = await api.createTemporarySession();
    expect(s.mode).toBe('temporary');
    expect(s.projectId).toBeNull();
  });

  it('returns empty session list with empty fixture', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    const list = await api.listSessions({});
    expect(list).toEqual([]);
  });

  it('listSessions includes created sessions', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    await api.createTemporarySession();
    const list = await api.listSessions({});
    expect(list).toHaveLength(1);
  });

  it('confirms an ai_suggested conclusion', async () => {
    const api = createMockBrainstormAssistantApi('mixed-conclusions');
    const conclusions = await api.listConclusions('10000000-0000-4000-a000-000000000001');
    const target = conclusions.find((c) => c.status === 'ai_suggested')!;
    const result = await api.confirmConclusion(
      '10000000-0000-4000-a000-000000000001',
      target.id,
      target.rowVersion,
    );
    expect(result.status).toBe('confirmed');
    expect(result.rowVersion).toBe(target.rowVersion + 1);
  });

  it('throws CONFLICT on row version mismatch with conflict scenario', async () => {
    const api = createMockBrainstormAssistantApi('conflict');
    await expect(
      api.confirmConclusion('10000000-0000-4000-a000-000000000001', '50000000-0000-4000-a000-000000000002', 99),
    ).rejects.toThrow(AssistantApiError);
  });

  it('throws ACCESS_DENIED for forbidden project', async () => {
    const api = createMockBrainstormAssistantApi('access-denied');
    await expect(api.getSession('session-1')).rejects.toThrow(AssistantApiError);
  });

  it('archives and restores a session', async () => {
    const api = createMockBrainstormAssistantApi('project-session');
    const sessionId = '10000000-0000-4000-a000-000000000001';
    const archived = await api.archiveSession(sessionId);
    expect(archived.status).toBe('archived');
    const restored = await api.restoreSession(sessionId);
    expect(restored.status).toBe('active');
  });

  it('retryStructuredExtraction succeeds for structured-failed scenario', async () => {
    const api = createMockBrainstormAssistantApi('structured-failed');
    const sessionId = '10000000-0000-4000-a000-000000000001';
    const turn = await api.retryStructuredExtraction(sessionId, 'turn-1');
    expect(turn.assistantMessage?.structuredExtractionStatus).toBe('succeeded');
  });
});
