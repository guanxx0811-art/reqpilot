import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { HttpUserStoryAssistantApi } from '@/features/ai-assistant/api/story-http';
import { StoryApiError } from '@/features/ai-assistant/api/story-errors';
import { ConnectionError, UnexpectedResponse } from '@/api/client';

function mockFetch(status: number, body: unknown, headers?: Record<string, string>) {
  const init: ResponseInit = {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  };
  if (status === 204) {
    return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(null, { status: 204, headers: init.headers }),
    );
  }
  return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    new Response(JSON.stringify(body), init),
  );
}

function mockFetchNetworkError() {
  return vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('Network error'));
}

function mockFetchText(status: number, body: string) {
  return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    new Response(body, { status, headers: { 'Content-Type': 'text/plain' } }),
  );
}

describe('HttpUserStoryAssistantApi — Generation', () => {
  let api: HttpUserStoryAssistantApi;

  beforeEach(() => {
    api = new HttpUserStoryAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('getGenerationReadiness maps ready status', async () => {
    mockFetch(200, {
      can_generate: true,
      readiness: 'ready',
      confirmed_count: 5,
      ai_suggested_count: 0,
      needs_clarification_count: 0,
      unresolved_items: [],
      requires_acknowledgement: false,
      blocking_reasons: [],
    });

    const r = await api.getGenerationReadiness('s-1');
    expect(r.status).toBe('ready');
    expect(r.confirmedCount).toBe(5);
    expect(r.aiSuggestedCount).toBe(0);
    expect(r.clarificationCount).toBe(0);
  });

  it('getGenerationReadiness maps partial status', async () => {
    mockFetch(200, {
      can_generate: true,
      readiness: 'partial',
      confirmed_count: 2,
      ai_suggested_count: 3,
      needs_clarification_count: 1,
      unresolved_items: [{ id: 'u-1' }],
      requires_acknowledgement: true,
      blocking_reasons: ['尚有 3 项 AI 建议未确认'],
    });

    const r = await api.getGenerationReadiness('s-1');
    expect(r.status).toBe('partial');
    expect(r.blockingReasons).toHaveLength(1);
  });

  it('getGenerationReadiness maps insufficient status', async () => {
    mockFetch(200, {
      can_generate: false,
      readiness: 'insufficient',
      confirmed_count: 0,
      ai_suggested_count: 0,
      needs_clarification_count: 3,
      unresolved_items: [],
      requires_acknowledgement: false,
      blocking_reasons: ['信息不足'],
    });

    const r = await api.getGenerationReadiness('s-1');
    expect(r.status).toBe('insufficient');
  });

  it('generateStories maps batch response', async () => {
    mockFetch(201, {
      id: 'b-1', session_id: 's-1', project_id: null,
      skill_run_id: 'run-1', batch_number: 1,
      generation_kind: 'initial', story_count: 3,
      status: 'completed', assumptions_acknowledged: false,
      created_at: '2026-08-01T12:00:00Z',
    });

    const batch = await api.generateStories('s-1');
    expect(batch.status).toBe('completed');
    expect(batch.storyCount).toBe(3);
  });

  it('listGenerationBatches returns batch list', async () => {
    mockFetch(200, [
      {
        id: 'b-1', session_id: 's-1', project_id: null,
        skill_run_id: 'run-1', batch_number: 1,
        generation_kind: 'initial', story_count: 3,
        status: 'completed', assumptions_acknowledged: false,
        created_at: '2026-08-01T12:00:00Z',
      },
    ]);

    const batches = await api.listGenerationBatches('s-1');
    expect(batches).toHaveLength(1);
  });
});

describe('HttpUserStoryAssistantApi — Stories', () => {
  let api: HttpUserStoryAssistantApi;

  beforeEach(() => {
    api = new HttpUserStoryAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('listStories enriches with version title', async () => {
    // listStories does: GET stories → then Promise.all(GET version for each story)
    // Use mockImplementation for sequential queue
    const responses = [
      // Call 0: list stories
      { status: 200, body: [{
        id: 'story-1', session_id: 's-1', project_id: null,
        origin_batch_id: 'b-1', story_number: 1,
        status: 'draft', adopted_version_id: 'v-1',
        row_version: 1, contains_assumptions: false,
        created_at: '2026-08-01T12:00:00Z',
        updated_at: '2026-08-01T12:00:00Z',
        discarded_at: null,
      }]},
      // Call 1: get adopted version for story-1
      { status: 200, body: {
        id: 'v-1', story_id: 'story-1', version_number: 1,
        title: '用户登录功能', user_role: '用户', goal: '登录',
        business_value: '高', description: '',
        acceptance_criteria: [], business_rules: [],
        assumptions: [], dependencies: [], risks: [],
        priority: null, change_source: 'ai_generated',
        change_reason: '', source_batch_id: 'b-1',
        source_skill_run_id: null, source_story_ids: null,
        created_at: '2026-08-01T12:00:00Z',
        is_adopted: true,
      }},
    ];
    let callIndex = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
      const r = responses[callIndex];
      callIndex++;
      return Promise.resolve(new Response(JSON.stringify(r.body), {
        status: r.status,
        headers: { 'Content-Type': 'application/json' },
      }));
    });

    const stories = await api.listStories('s-1');
    expect(stories).toHaveLength(1);
    expect(stories[0].title).toBe('用户登录功能');
    expect(stories[0].adoptedVersionNumber).toBe(1);
    expect(stories[0].sessionId).toBe('s-1');
  });

  it('listStories falls back to story number for title', async () => {
    const responses = [
      { status: 200, body: [{
        id: 'story-2', session_id: 's-1', project_id: null,
        origin_batch_id: null, story_number: 2,
        status: 'draft', adopted_version_id: null,
        row_version: 1, contains_assumptions: false,
        created_at: '2026-08-01T12:00:00Z',
        updated_at: '2026-08-01T12:00:00Z',
        discarded_at: null,
      }]},
      // versions list returns empty
      { status: 200, body: [] },
    ];
    let callIndex = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
      const r = responses[callIndex];
      callIndex++;
      return Promise.resolve(new Response(JSON.stringify(r.body), {
        status: r.status,
        headers: { 'Content-Type': 'application/json' },
      }));
    });

    const stories = await api.listStories('s-1');
    expect(stories[0].title).toBe('Story #2');
  });

  it('getStory returns detail view', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    const responses = [
      // Call 0: GET story
      { status: 200, body: {
        id: 'story-1', session_id: 's-1', project_id: null,
        origin_batch_id: 'b-1', story_number: 1,
        status: 'draft', adopted_version_id: 'v-1',
        row_version: 1, contains_assumptions: false,
        created_at: '2026-08-01T12:00:00Z',
        updated_at: '2026-08-01T12:00:00Z',
        discarded_at: null,
      }},
      // Call 1: GET version for title
      { status: 200, body: {
        id: 'v-1', story_id: 'story-1', version_number: 1,
        title: '用户登录功能', user_role: '用户', goal: '登录',
        business_value: '高', description: '',
        acceptance_criteria: [], business_rules: [],
        assumptions: [], dependencies: [], risks: [],
        priority: null, change_source: 'ai_generated',
        change_reason: '', source_batch_id: 'b-1',
        source_skill_run_id: null, source_story_ids: null,
        created_at: '2026-08-01T12:00:00Z',
        is_adopted: true,
      }},
    ];
    let callIndex = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
      const r = responses[callIndex];
      callIndex++;
      return Promise.resolve(new Response(JSON.stringify(r.body), {
        status: r.status,
        headers: { 'Content-Type': 'application/json' },
      }));
    });

    const detail = await api.getStory('story-1');
    expect(detail.id).toBe('story-1');
    expect(detail.title).toBe('用户登录功能');
    expect(detail.adoptedVersionId).toBe('v-1');
    expect(detail.rowVersion).toBe(1);
  });

  it('confirmStory passes expected_row_version', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    const fetchSpy = mockFetch(200, {
      id: 'story-1', session_id: 's-1', story_number: 1,
      status: 'confirmed', adopted_version_id: 'v-1',
      row_version: 2, contains_assumptions: false,
      created_at: '2026-08-01T12:00:00Z',
      updated_at: '2026-08-01T12:00:00Z',
    });

    const result = await api.confirmStory('story-1', 1);
    expect(result.status).toBe('confirmed');

    const callBody = JSON.parse(fetchSpy.mock.calls[0][1]!.body as string);
    expect(callBody.expected_row_version).toBe(1);
  });

  it('discardStory returns void', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');
    mockFetch(200, { id: 'story-1', status: 'discarded' });
    await expect(api.discardStory('story-1', 1)).resolves.toBeUndefined();
  });
});

describe('HttpUserStoryAssistantApi — Versions', () => {
  let api: HttpUserStoryAssistantApi;

  beforeEach(() => {
    api = new HttpUserStoryAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('listStoryVersions returns mapped versions', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    mockFetch(200, [
      {
        id: 'v-2', story_id: 'story-1', version_number: 2,
        title: 'v2 title', user_role: 'admin', goal: 'manage',
        business_value: 'high', description: 'desc',
        acceptance_criteria: ['ac1'], business_rules: [],
        assumptions: [], dependencies: [], risks: [],
        priority: 'high', change_source: 'user_edit',
        change_reason: '修正', source_batch_id: null,
        source_skill_run_id: null, source_story_ids: null,
        created_at: '2026-08-01T12:00:00Z',
        is_adopted: true,
      },
    ]);

    const versions = await api.listStoryVersions('story-1');
    expect(versions).toHaveLength(1);
    expect(versions[0].title).toBe('v2 title');
    expect(versions[0].changeSource).toBe('user_edit');
    expect(versions[0].isAdopted).toBe(true);
  });

  it('getStoryVersion returns single version', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    mockFetch(200, {
      id: 'v-1', story_id: 'story-1', version_number: 1,
      title: '版本1', user_role: 'user', goal: 'goal',
      business_value: 'value', description: '',
      acceptance_criteria: [], business_rules: [],
      assumptions: [], dependencies: [], risks: [],
      priority: null, change_source: 'ai_generated',
      change_reason: '', source_batch_id: null,
      source_skill_run_id: null, source_story_ids: null,
      created_at: '2026-08-01T12:00:00Z',
      is_adopted: false,
    });

    const version = await api.getStoryVersion('story-1', 'v-1');
    expect(version.title).toBe('版本1');
    expect(version.changeSource).toBe('ai_generated');
  });

  it('compareStoryVersions resolves version numbers', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    const responses = [
      // Call 0: resolve version number for v-1
      { status: 200, body: { id: 'v-1', version_number: 1 } },
      // Call 1: resolve version number for v-2
      { status: 200, body: { id: 'v-2', version_number: 2 } },
      // Call 2: compare endpoint
      { status: 200, body: [{
        field_name: 'title', old_value: '旧标题', new_value: '新标题',
        change_type: 'changed', left_is_adopted: true, right_is_adopted: false,
      }]},
    ];
    let callIndex = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
      const r = responses[callIndex];
      callIndex++;
      return Promise.resolve(new Response(JSON.stringify(r.body), {
        status: r.status,
        headers: { 'Content-Type': 'application/json' },
      }));
    });

    const diffs = await api.compareStoryVersions('story-1', 'v-1', 'v-2');
    expect(diffs).toHaveLength(1);
    expect(diffs[0].fieldName).toBe('title');
    expect(diffs[0].leftValue).toBe('旧标题');
    expect(diffs[0].rightValue).toBe('新标题');
    expect(diffs[0].changeType).toBe('changed');
  });

  it('adoptStoryVersion posts with row version', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    mockFetch(200, {
      id: 'story-1', session_id: 's-1', story_number: 1,
      status: 'draft', adopted_version_id: 'v-2',
      row_version: 2, contains_assumptions: false,
    });

    const result = await api.adoptStoryVersion('story-1', 'v-2', 1);
    expect(result.adoptedVersionId).toBe('v-2');
    expect(result.rowVersion).toBe(2);
  });
});

describe('HttpUserStoryAssistantApi — Edit', () => {
  let api: HttpUserStoryAssistantApi;

  beforeEach(() => {
    api = new HttpUserStoryAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('editStory patches and re-fetches detail', async () => {
    (api as unknown as { storySessionCache: Map<string, string> }).storySessionCache.set('story-1', 's-1');

    const responses = [
      // Call 0: PATCH story (returns version)
      { status: 200, body: { id: 'v-3', version_number: 3 } },
      // Call 1: re-fetch story detail
      { status: 200, body: {
        id: 'story-1', session_id: 's-1', story_number: 1,
        status: 'draft', adopted_version_id: null,
        row_version: 3, contains_assumptions: false,
        created_at: '2026-08-01T12:00:00Z',
        updated_at: '2026-08-01T12:00:00Z',
      }},
    ];
    let callIndex = 0;
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
      const r = responses[callIndex];
      callIndex++;
      return Promise.resolve(new Response(JSON.stringify(r.body), {
        status: r.status,
        headers: { 'Content-Type': 'application/json' },
      }));
    });

    const result = await api.editStory('story-1', {
      title: '修改后的标题',
      userRole: '管理员',
      adoptAfterSave: true,
    }, 2);

    expect(result.rowVersion).toBe(3);
  });
});

describe('HttpUserStoryAssistantApi — Error handling', () => {
  let api: HttpUserStoryAssistantApi;

  beforeEach(() => {
    api = new HttpUserStoryAssistantApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('throws ConnectionError on network failure', async () => {
    mockFetchNetworkError();
    await expect(api.getGenerationReadiness('s-1')).rejects.toThrow(ConnectionError);
  });

  it('throws UnexpectedResponse on non-JSON', async () => {
    mockFetchText(200, '<html>error</html>');
    await expect(api.getGenerationReadiness('s-1')).rejects.toThrow(UnexpectedResponse);
  });

  it('throws StoryApiError on 404 story', async () => {
    mockFetch(404, { detail: 'Story not found' });
    await expect(api.getGenerationReadiness('s-1')).rejects.toMatchObject({
      code: 'STORY_NOT_FOUND',
    });
  });

  it('throws StoryApiError on 409 row version conflict', async () => {
    mockFetch(409, { detail: 'StoryVersionRowConflictError' });
    await expect(api.getGenerationReadiness('s-1')).rejects.toMatchObject({
      code: 'STORY_ROW_VERSION_CONFLICT',
    });
  });

  it('throws StoryApiError on 422 insufficient', async () => {
    mockFetch(422, { detail: 'StoryGenerationNotReadyError: insufficient conclusions' });
    await expect(api.generateStories('s-1')).rejects.toMatchObject({
      code: 'SESSION_INSUFFICIENT',
    });
  });

  it('throws StoryApiError on 403 temp session', async () => {
    mockFetch(403, { detail: 'Temporary session forbidden' });
    await expect(api.getGenerationReadiness('s-1')).rejects.toMatchObject({
      code: 'TEMPORARY_SESSION',
    });
  });

  it('throws StoryApiError on 422 not ready', async () => {
    mockFetch(422, { detail: 'StoryGenerationNotReadyError: acknowledgement required' });
    await expect(api.generateStories('s-1')).rejects.toMatchObject({
      code: 'SESSION_NOT_READY',
    });
  });
});
