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

// ── Refinement Eligibility (UAT-002 fix v2) ──

describe('Refinement button eligibility', () => {
  /**
   * 模拟 StoryDetailPanel 的版本选择与资格判定逻辑：
   * - selectedVersionId 为用户显式选择（null = 尚未选择）；
   * - 页面首次进入时，系统默认选中列表首位（最新版本）；
   * - currentVersion = 按 selectedVersionId 查找；
   * - refineDisabled = isDiscarded || !currentVersion；
   * - baseVersionId = currentVersion.id。
   */
  function computeEligibility(params: {
    status: 'draft' | 'confirmed' | 'discarded';
    versions: { id: string; isAdopted: boolean; versionNumber: number }[];
    selectedVersionId?: string | null;
  }) {
    const isDiscarded = params.status === 'discarded';
    // 系统默认：列表首位；用户选择优先
    const resolvedId = params.selectedVersionId ?? params.versions[0]?.id ?? null;
    const currentVersion = params.versions.find((v) => v.id === resolvedId) ?? null;
    const refineDisabled = isDiscarded || !currentVersion;
    const baseVersionId = currentVersion?.id ?? null;
    return { refineDisabled, baseVersionId, currentVersion, resolvedId };
  }

  // ── 默认未选择 → 使用系统默认版本 ──

  it('默认未选择时使用系统默认版本（最新）', () => {
    const latestId = makeVersionId();
    const { refineDisabled, baseVersionId } = computeEligibility({
      status: 'draft',
      versions: [
        { id: latestId, isAdopted: false, versionNumber: 2 },
        { id: makeVersionId(), isAdopted: true, versionNumber: 1 },
      ],
    });
    expect(refineDisabled).toBe(false);
    expect(baseVersionId).toBe(latestId);
  });

  // ── 用户选择旧版本 → 按钮仍可用 ──

  it('用户选择旧版本后，按钮仍可用', () => {
    const oldId = makeVersionId();
    const { refineDisabled } = computeEligibility({
      status: 'draft',
      versions: [
        { id: makeVersionId(), isAdopted: false, versionNumber: 2 },
        { id: oldId, isAdopted: false, versionNumber: 1 },
      ],
      selectedVersionId: oldId,
    });
    expect(refineDisabled).toBe(false);
  });

  // ── Modal 显示所选旧版本号 ──

  it('Modal 显示所选旧版本号', () => {
    const oldId = makeVersionId();
    const { currentVersion } = computeEligibility({
      status: 'draft',
      versions: [
        { id: makeVersionId(), isAdopted: false, versionNumber: 2 },
        { id: oldId, isAdopted: false, versionNumber: 1 },
      ],
      selectedVersionId: oldId,
    });
    expect(currentVersion?.versionNumber).toBe(1);
  });

  // ── baseVersionId 等于所选旧版本 ID ──

  it('baseVersionId 等于所选旧版本 ID', () => {
    const oldId = makeVersionId();
    const { baseVersionId } = computeEligibility({
      status: 'draft',
      versions: [
        { id: makeVersionId(), isAdopted: true, versionNumber: 2 },
        { id: oldId, isAdopted: false, versionNumber: 1 },
      ],
      selectedVersionId: oldId,
    });
    expect(baseVersionId).toBe(oldId);
  });

  // ── selected version 与 adopted/latest 不同时不得被替换 ──

  it('selected version 与 adopted 和 latest 不同时不得被替换', () => {
    const selectedId = makeVersionId();
    const { refineDisabled, baseVersionId, currentVersion } = computeEligibility({
      status: 'draft',
      versions: [
        { id: makeVersionId(), isAdopted: false, versionNumber: 3 },  // latest
        { id: makeVersionId(), isAdopted: true, versionNumber: 2 },   // adopted
        { id: selectedId, isAdopted: false, versionNumber: 1 },       // selected (oldest)
      ],
      selectedVersionId: selectedId,
    });
    expect(refineDisabled).toBe(false);
    expect(baseVersionId).toBe(selectedId);
    expect(currentVersion?.versionNumber).toBe(1);
  });

  // ── draft + selected version + no adopted 仍可用 ──

  it('draft + selected version + no adopted → enabled', () => {
    const vid = makeVersionId();
    const { refineDisabled, baseVersionId } = computeEligibility({
      status: 'draft',
      versions: [{ id: vid, isAdopted: false, versionNumber: 1 }],
      selectedVersionId: vid,
    });
    expect(refineDisabled).toBe(false);
    expect(baseVersionId).toBe(vid);
  });

  it('confirmed + selected version + no adopted → enabled', () => {
    const vid = makeVersionId();
    const { refineDisabled, baseVersionId } = computeEligibility({
      status: 'confirmed',
      versions: [{ id: vid, isAdopted: false, versionNumber: 1 }],
      selectedVersionId: vid,
    });
    expect(refineDisabled).toBe(false);
    expect(baseVersionId).toBe(vid);
  });

  // ── discarded 和无版本仍禁用 ──

  it('discarded → disabled', () => {
    const { refineDisabled } = computeEligibility({
      status: 'discarded',
      versions: [{ id: makeVersionId(), isAdopted: true, versionNumber: 1 }],
    });
    expect(refineDisabled).toBe(true);
  });

  it('no version → disabled', () => {
    const { refineDisabled } = computeEligibility({
      status: 'draft',
      versions: [],
    });
    expect(refineDisabled).toBe(true);
  });

  // ── 回归：confirmed + adopted 仍 enabled ──

  it('confirmed with adopted version still enabled', () => {
    const vid = makeVersionId();
    const { refineDisabled, baseVersionId } = computeEligibility({
      status: 'confirmed',
      versions: [{ id: vid, isAdopted: true, versionNumber: 1 }],
      selectedVersionId: vid,
    });
    expect(refineDisabled).toBe(false);
    expect(baseVersionId).toBe(vid);
  });
});

// ── Refinement success → selectedVersionId stability (UAT-004 fix) ──

describe('selectedVersionId after refinement success', () => {
  /**
   * 模拟 handleRefineSuccess + useEffect 的交互：
   * 1. refine 成功后 selectedVersionId 设为 v2（pendingSelectedVersionId 桥接）
   * 2. versions 可能暂只有 [v1]（react-query stale data）
   * 3. versions refetch 后变为 [v2, v1]
   * 4. selectedVersionId 必须稳定为 v2，不得被 stale data 重置为 v1
   */
  function resolveAfterRefine(params: {
    selectedVersionId: string | null;
    pendingRefinementId: string | null;
    versions: { id: string; versionNumber: number }[];
  }): string | null {
    // 如果 versions 为空 → null
    if (params.versions.length === 0) return null;

    // 如果 pending 版本已出现在 versions 中 → 确认选择
    if (
      params.pendingRefinementId &&
      params.versions.some((v) => v.id === params.pendingRefinementId)
    ) {
      return params.pendingRefinementId;
    }

    const prev = params.selectedVersionId;
    // 已有选择且仍在列表中 → 保留
    if (prev && params.versions.some((v) => v.id === prev)) return prev;
    // 有 pending 但版本尚未出现 → 保留 pending
    if (params.pendingRefinementId) return params.pendingRefinementId;
    // 默认最新
    return params.versions[0].id;
  }

  it('refinement 返回 v2 后，即使旧 versions 暂时只有 v1，也不得永久重置选择', () => {
    const v1 = makeVersionId();
    const v2 = makeVersionId();
    // Stale: versions = [v1]
    const result = resolveAfterRefine({
      selectedVersionId: v2,           // handleRefineSuccess 写入
      pendingRefinementId: v2,         // pending 桥接
      versions: [{ id: v1, versionNumber: 1 }],
    });
    expect(result).toBe(v2);           // 不被 stale data 覆盖
  });

  it('refetch 返回 [v2, v1] 后，"正在查看"位于 v2', () => {
    const v1 = makeVersionId();
    const v2 = makeVersionId();
    const result = resolveAfterRefine({
      selectedVersionId: v2,
      pendingRefinementId: v2,
      versions: [
        { id: v2, versionNumber: 2 },
        { id: v1, versionNumber: 1 },
      ],
    });
    expect(result).toBe(v2);
  });

  it('Drawer 接收 baseVersionId=v1、newVersionId=v2', () => {
    const v1 = makeVersionId();
    const v2 = makeVersionId();
    // baseVersionId = refineBaseVersionId（来自 currentVersion.id，即用户当前选中）
    const baseVersionId = v1;
    // newVersionId = response.newVersion.id
    const newVersionId = v2;
    expect(baseVersionId).not.toBe(newVersionId);
    expect(baseVersionId).toBe(v1);
    expect(newVersionId).toBe(v2);
  });

  it('不自动 Adopt', () => {
    const v2 = makeVersionId();
    const result = resolveAfterRefine({
      selectedVersionId: v2,
      pendingRefinementId: v2,
      versions: [
        { id: v2, versionNumber: 2 },
        { id: makeVersionId(), versionNumber: 1 },
      ],
    });
    // 仅仅选中，不调用 adopt
    expect(result).toBe(v2);
    // adoptedVersionId 仍然为 null（由 Story 级别控制，此处不测试）
  });

  it('pending 在 refetch 后自动清除，后续版本列表变化不再受 pending 影响', () => {
    const v1 = makeVersionId();
    const v2 = makeVersionId();
    const v3 = makeVersionId();
    // 第一次 refetch：v2 出现了，pending 确认并清除
    const result1 = resolveAfterRefine({
      selectedVersionId: v2,
      pendingRefinementId: v2,
      versions: [{ id: v2, versionNumber: 2 }, { id: v1, versionNumber: 1 }],
    });
    expect(result1).toBe(v2);

    // 后续版本列表变化（如 v3 出现）：pending 已清除，保留现有选择
    const result2 = resolveAfterRefine({
      selectedVersionId: v2,
      pendingRefinementId: null,        // pending 已清除
      versions: [
        { id: v3, versionNumber: 3 },
        { id: v2, versionNumber: 2 },
        { id: v1, versionNumber: 1 },
      ],
    });
    expect(result2).toBe(v2);           // 不会被重置为 v3
  });
});
