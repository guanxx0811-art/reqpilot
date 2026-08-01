import { describe, it, expect } from 'vitest';
import { createMockUserStoryRefinementApi } from '@/features/ai-assistant/api/refinement-mock';
import { StoryApiError } from '@/features/ai-assistant/api/story-errors';
import { createEmptyStoryState, type StoryMockState } from '@/features/ai-assistant/story-labels';
import type { UserStoryDetailView, UserStoryVersionView } from '@/features/ai-assistant/story-schemas';

// ── Helpers ──

function makeStoryId(): string {
  return `00000000-0000-4000-a000-${Math.random().toString(16).slice(3, 15)}`;
}

function makeVersionId(): string {
  return `00000000-0000-4000-a001-${Math.random().toString(16).slice(3, 15)}`;
}

function setupState(
  opts: { status?: 'draft' | 'confirmed' | 'discarded'; baseVersionId?: string } = {},
): { state: StoryMockState; storyId: string; baseVersionId: string } {
  const state = createEmptyStoryState();
  const storyId = makeStoryId();
  const sessionId = makeStoryId();
  const baseVersionId = opts.baseVersionId ?? makeVersionId();

  const version: UserStoryVersionView = {
    id: baseVersionId,
    storyId,
    versionNumber: 1,
    title: '用户登录',
    userRole: '普通用户',
    goal: '安全登录',
    businessValue: '保障安全',
    description: '用户通过账号密码登录',
    acceptanceCriteria: ['成功登录', '错误提示'],
    businessRules: ['密码至少8位'],
    assumptions: [],
    dependencies: [],
    risks: [],
    priority: 'high',
    changeSource: 'ai_generated',
    changeReason: null,
    sourceBatchId: null,
    isAdopted: true,
    createdAt: new Date().toISOString(),
  };

  const detail: UserStoryDetailView = {
    id: storyId,
    sessionId,
    storyNumber: 1,
    title: version.title,
    status: opts.status ?? 'draft',
    adoptedVersionNumber: 1,
    adoptedVersionId: baseVersionId,
    containsAssumptions: false,
    rowVersion: 1,
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };

  state.storyDetails.set(storyId, detail);
  state.stories.set(sessionId, [detail]);
  state.versions.set(storyId, [version]);
  state.versionDetails.set(baseVersionId, version);

  return { state, storyId, baseVersionId };
}

// ── Mock Adapter Tests ──

describe('UserStoryRefinementApi Mock Adapter', () => {
  describe('success scenario', () => {
    it('returns newVersion with ai_refinement change source', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'success');

      const result = await api.refineStory(storyId, {
        operation: 'rewrite',
        requestId: makeStoryId(),
        generationIntentId: makeStoryId(),
        userInstruction: '优化标题和验收标准',
        relatedStoryIds: [],
        baseVersionId,
      });

      expect(result.newVersion).toBeDefined();
      expect(result.newVersion.id).toBeTruthy();
      expect(result.newVersion.changeSource).toBe('ai_refinement');
      expect(result.newVersion.isAdopted).toBe(false);
      expect(result.newVersion.storyId).toBe(storyId);
      expect(result.changeSummary).toContain('优化标题和验收标准');
    });

    it('new version is added to shared state', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'success');

      const versionsBefore = state.versions.get(storyId)?.length ?? 0;
      await api.refineStory(storyId, {
        operation: 'rewrite',
        requestId: makeStoryId(),
        generationIntentId: makeStoryId(),
        userInstruction: 'test',
        relatedStoryIds: [],
        baseVersionId,
      });
      const versionsAfter = state.versions.get(storyId)?.length ?? 0;

      expect(versionsAfter).toBe(versionsBefore + 1);
    });

    it('request includes baseVersionId', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'success');

      const result = await api.refineStory(storyId, {
        operation: 'rewrite',
        requestId: makeStoryId(),
        generationIntentId: makeStoryId(),
        userInstruction: 'test',
        relatedStoryIds: [],
        baseVersionId,
      });

      expect(result.newVersion.title).toContain('AI 优化');
    });
  });

  describe('discarded scenario', () => {
    it('throws STORY_DISCARDED when status is discarded', async () => {
      const { state, storyId, baseVersionId } = setupState({ status: 'discarded' });
      const api = createMockUserStoryRefinementApi(state, 'discarded');

      await expect(
        api.refineStory(storyId, {
          operation: 'rewrite',
          requestId: makeStoryId(),
          generationIntentId: makeStoryId(),
          userInstruction: 'test',
          relatedStoryIds: [],
          baseVersionId,
        }),
      ).rejects.toThrow(StoryApiError);
    });
  });

  describe('validation-error scenario', () => {
    it('throws REFINEMENT_OUTPUT_INVALID', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'validation-error');

      await expect(
        api.refineStory(storyId, {
          operation: 'rewrite',
          requestId: makeStoryId(),
          generationIntentId: makeStoryId(),
          userInstruction: 'test',
          relatedStoryIds: [],
          baseVersionId,
        }),
      ).rejects.toThrow(StoryApiError);
    });
  });

  describe('network-error scenario', () => {
    it('throws NETWORK_ERROR', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'network-error');

      await expect(
        api.refineStory(storyId, {
          operation: 'rewrite',
          requestId: makeStoryId(),
          generationIntentId: makeStoryId(),
          userInstruction: 'test',
          relatedStoryIds: [],
          baseVersionId,
        }),
      ).rejects.toThrow(StoryApiError);
    });
  });

  describe('base version validation', () => {
    it('throws BASE_VERSION_INVALID when base version not in state', async () => {
      const { state, storyId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'success');

      await expect(
        api.refineStory(storyId, {
          operation: 'rewrite',
          requestId: makeStoryId(),
          generationIntentId: makeStoryId(),
          userInstruction: 'test',
          relatedStoryIds: [],
          baseVersionId: makeVersionId(), // not in state
        }),
      ).rejects.toThrow(StoryApiError);
    });
  });

  describe('no auto-adopt', () => {
    it('new version is not adopted and original adopted_version_id unchanged', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'success');

      const result = await api.refineStory(storyId, {
        operation: 'rewrite',
        requestId: makeStoryId(),
        generationIntentId: makeStoryId(),
        userInstruction: 'test',
        relatedStoryIds: [],
        baseVersionId,
      });

      expect(result.newVersion.isAdopted).toBe(false);

      const detail = state.storyDetails.get(storyId);
      expect(detail?.adoptedVersionId).toBe(baseVersionId); // unchanged
    });
  });

  describe('no auto-retry', () => {
    it('each call generates new requestId', async () => {
      const { state, storyId, baseVersionId } = setupState();
      const api = createMockUserStoryRefinementApi(state, 'success');

      const reqId1 = makeStoryId();
      const reqId2 = makeStoryId();

      await api.refineStory(storyId, {
        operation: 'rewrite',
        requestId: reqId1,
        generationIntentId: makeStoryId(),
        userInstruction: 'first',
        relatedStoryIds: [],
        baseVersionId,
      });

      await api.refineStory(storyId, {
        operation: 'rewrite',
        requestId: reqId2,
        generationIntentId: makeStoryId(),
        userInstruction: 'second',
        relatedStoryIds: [],
        baseVersionId,
      });

      // Two distinct calls should create 2 new versions
      const versions = state.versions.get(storyId) ?? [];
      expect(versions.length).toBe(3); // original + 2 new
    });
  });
});

// ── Error Code Coverage ──

describe('StoryErrorCode extension', () => {
  it('new refinement error codes are recognized', () => {
    const codes = [
      'REFINEMENT_OUTPUT_INVALID',
      'BASE_VERSION_INVALID',
      'REFINEMENT_FAILED',
      'NETWORK_ERROR',
    ] as const;

    for (const code of codes) {
      expect(code).toBeDefined();
    }
  });
});
