import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { HttpUserStoryExportApi, ExportHttpError, ExportNetworkError } from '@/features/ai-assistant/api/export-http';
import { createMockUserStoryExportApi } from '@/features/ai-assistant/api/export-mock';
import { isStoryExportable, hasAdoptedStories } from '@/features/ai-assistant/api/export-eligibility';
import type { UserStorySummaryView } from '@/features/ai-assistant/story-schemas';

// ── Helpers ──

function makeStory(overrides: Partial<UserStorySummaryView> = {}): UserStorySummaryView {
  return {
    id: '00000000-0000-4000-a000-000000000001',
    sessionId: '00000000-0000-4000-a000-000000000010',
    storyNumber: 1,
    title: '用户登录',
    status: 'draft',
    adoptedVersionNumber: 1,
    containsAssumptions: false,
    createdAt: '2026-08-01T12:00:00Z',
    updatedAt: '2026-08-01T12:00:00Z',
    ...overrides,
  };
}

function mockFetchBlob(
  status: number,
  body: Uint8Array | string,
  mediaType: string,
  disposition: string,
) {
  const blob = typeof body === 'string' ? new TextEncoder().encode(body) : body;
  return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    new Response(new Blob([blob], { type: mediaType }), {
      status,
      headers: {
        'Content-Type': mediaType,
        'Content-Disposition': disposition,
      },
    }),
  );
}

function mockFetchJson(status: number, body: Record<string, unknown>) {
  return vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  );
}

function mockFetchNetworkError() {
  return vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('Network error'));
}

// ── Tests ──

describe('HttpUserStoryExportApi', () => {
  let api: HttpUserStoryExportApi;

  beforeEach(() => {
    api = new HttpUserStoryExportApi();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  // ── MIME type ──

  it('returns text/markdown for markdown format', async () => {
    mockFetchBlob(200, '# story', 'text/markdown; charset=utf-8', 'attachment; filename="export.md"');
    const result = await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
    expect(result.mediaType).toContain('text/markdown');
  });

  it('returns text/plain for txt format', async () => {
    mockFetchBlob(200, 'story', 'text/plain; charset=utf-8', 'attachment; filename="export.txt"');
    const result = await api.exportStories({ sessionId: 's-1', format: 'txt', scope: 'selected', storyIds: ['st-1'] });
    expect(result.mediaType).toContain('text/plain');
  });

  it('returns xlsx MIME for xlsx format', async () => {
    const buf = new Uint8Array([0x50, 0x4b]);
    mockFetchBlob(200, buf, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'attachment; filename="export.xlsx"');
    const result = await api.exportStories({ sessionId: 's-1', format: 'xlsx', scope: 'selected', storyIds: ['st-1'] });
    expect(result.mediaType).toContain('spreadsheetml');
  });

  // ── Content-Disposition filename* ──

  it('parses filename* with UTF-8 encoding', async () => {
    mockFetchBlob(200, '# story', 'text/markdown; charset=utf-8',
      "attachment; filename=\"fallback.md\"; filename*=UTF-8''ReqPilot_%E9%A1%B9%E7%9B%AE_%E7%94%A8%E6%88%B7%E6%95%85%E4%BA%8B_20260801-1200.md");
    const result = await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
    // "ReqPilot_项目_用户故事_20260801-1200.md"
    expect(result.filename).toBe('ReqPilot_项目_用户故事_20260801-1200.md');
  });

  it('falls back to filename when filename* not present', async () => {
    mockFetchBlob(200, '# story', 'text/markdown; charset=utf-8',
      'attachment; filename="ReqPilot_export.md"');
    const result = await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
    expect(result.filename).toBe('ReqPilot_export.md');
  });

  it('uses default filename when Content-Disposition is missing', async () => {
    mockFetchBlob(200, '# story', 'text/markdown; charset=utf-8', '');
    const result = await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
    expect(result.filename).toContain('ReqPilot');
    expect(result.filename).toContain('.md');
  });

  // ── Request body ──

  it('sends story_ids for selected scope', async () => {
    const fetchSpy = mockFetchBlob(200, '# story', 'text/markdown; charset=utf-8', 'attachment; filename="e.md"');
    await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
    const callArg = fetchSpy.mock.calls[0];
    const body = JSON.parse(callArg[1]!.body as string);
    expect(body.scope).toBe('selected');
    expect(body.story_ids).toEqual(['st-1']);
  });

  it('sends empty story_ids for all_adopted scope', async () => {
    const fetchSpy = mockFetchBlob(200, '# story', 'text/markdown; charset=utf-8', 'attachment; filename="e.md"');
    await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'all_adopted' });
    const callArg = fetchSpy.mock.calls[0];
    const body = JSON.parse(callArg[1]!.body as string);
    expect(body.scope).toBe('all_adopted');
    expect(body.story_ids).toEqual([]);
  });

  // ── Error handling ──

  it('throws ExportHttpError on 422 with detail', async () => {
    mockFetchJson(422, { detail: '当前 Story 没有采用版本' });
    try {
      await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportHttpError);
      expect((e as ExportHttpError).httpStatus).toBe(422);
      expect((e as ExportHttpError).detail).toBe('当前 Story 没有采用版本');
    }
  });

  it('throws ExportHttpError on 404', async () => {
    mockFetchJson(404, { detail: 'Session 不存在' });
    try {
      await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportHttpError);
      expect((e as ExportHttpError).httpStatus).toBe(404);
    }
  });

  it('throws ExportHttpError on 500', async () => {
    mockFetchJson(500, { detail: '内部错误' });
    try {
      await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportHttpError);
      expect((e as ExportHttpError).httpStatus).toBe(500);
    }
  });

  it('throws ExportNetworkError on network failure', async () => {
    mockFetchNetworkError();
    try {
      await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportNetworkError);
    }
  });
});

// ── Mock Adapter ──

describe('MockUserStoryExportApi', () => {
  it('returns markdown format with correct MIME', async () => {
    const api = createMockUserStoryExportApi('default');
    const result = await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
    expect(result.mediaType).toContain('text/markdown');
    expect(result.filename).toContain('.md');
    expect(result.blob).toBeInstanceOf(Blob);
  });

  it('returns txt format with correct MIME', async () => {
    const api = createMockUserStoryExportApi('default');
    const result = await api.exportStories({ sessionId: 's-1', format: 'txt', scope: 'selected', storyIds: ['st-1'] });
    expect(result.mediaType).toContain('text/plain');
    expect(result.filename).toContain('.txt');
  });

  it('returns xlsx format with correct MIME', async () => {
    const api = createMockUserStoryExportApi('default');
    const result = await api.exportStories({ sessionId: 's-1', format: 'xlsx', scope: 'selected', storyIds: ['st-1'] });
    expect(result.mediaType).toContain('spreadsheetml');
    expect(result.filename).toContain('.xlsx');
  });

  it('throws 422 error on error-422 scenario', async () => {
    const api = createMockUserStoryExportApi('error-422');
    try {
      await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportHttpError);
      expect((e as ExportHttpError).httpStatus).toBe(422);
    }
  });

  it('throws 404 error on error-404 scenario', async () => {
    const api = createMockUserStoryExportApi('error-404');
    try {
      await api.exportStories({ sessionId: 's-1', format: 'markdown', scope: 'selected', storyIds: ['st-1'] });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportHttpError);
      expect((e as ExportHttpError).httpStatus).toBe(404);
    }
  });

  it('422 for all_adopted includes unadopted story detail', async () => {
    const api = createMockUserStoryExportApi('error-422');
    try {
      await api.exportStories({ sessionId: 's-1', format: 'xlsx', scope: 'all_adopted' });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ExportHttpError);
      expect((e as ExportHttpError).detail).toContain('未采用');
    }
  });
});

// ── Eligibility ──

describe('isStoryExportable', () => {
  it('returns exportable for draft story with adopted version', () => {
    const story = makeStory({ status: 'draft', adoptedVersionNumber: 1 });
    expect(isStoryExportable(story)).toEqual({ exportable: true });
  });

  it('returns exportable for confirmed story with adopted version', () => {
    const story = makeStory({ status: 'confirmed', adoptedVersionNumber: 2 });
    expect(isStoryExportable(story)).toEqual({ exportable: true });
  });

  it('disables for discarded story', () => {
    const story = makeStory({ status: 'discarded', adoptedVersionNumber: 1 });
    const result = isStoryExportable(story);
    expect(result.exportable).toBe(false);
    expect(result.reason).toContain('废弃');
  });

  it('disables when no adopted version', () => {
    const story = makeStory({ status: 'draft', adoptedVersionNumber: null });
    const result = isStoryExportable(story);
    expect(result.exportable).toBe(false);
    expect(result.reason).toContain('采用');
  });

  it('disables when story is undefined', () => {
    const result = isStoryExportable(undefined);
    expect(result.exportable).toBe(false);
    expect(result.reason).toContain('未选中');
  });

  it('allows draft with adopted version', () => {
    const story = makeStory({ status: 'draft', adoptedVersionNumber: 1 });
    expect(isStoryExportable(story).exportable).toBe(true);
  });
});

describe('hasAdoptedStories', () => {
  it('returns true when at least one story is adopted', () => {
    const stories = [
      makeStory({ id: '1', status: 'draft', adoptedVersionNumber: null }),
      makeStory({ id: '2', status: 'confirmed', adoptedVersionNumber: 1 }),
    ];
    expect(hasAdoptedStories(stories)).toBe(true);
  });

  it('returns false when no story has adopted version', () => {
    const stories = [
      makeStory({ id: '1', status: 'draft', adoptedVersionNumber: null }),
      makeStory({ id: '2', status: 'draft', adoptedVersionNumber: null }),
    ];
    expect(hasAdoptedStories(stories)).toBe(false);
  });

  it('returns false when all adopted stories are discarded', () => {
    const stories = [
      makeStory({ id: '1', status: 'discarded', adoptedVersionNumber: 1 }),
    ];
    expect(hasAdoptedStories(stories)).toBe(false);
  });

  it('returns false for empty array', () => {
    expect(hasAdoptedStories([])).toBe(false);
  });
});
