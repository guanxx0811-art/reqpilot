import type { GenerationReadinessView, GenerationBatchView, UserStorySummaryView, UserStoryDetailView, UserStoryVersionView, UserStorySourceRefView } from '../story-schemas';
import type { StoryMockState } from '../story-labels';

// ── Fixed UUIDs ──

const ID = {
  SESSION: '10000000-0000-4000-a000-000000000001',
  BATCH_1: 'b0000000-0000-4000-a000-000000000001',
  STORY_1: 'c0000000-0000-4000-a000-000000000001',
  STORY_2: 'c0000000-0000-4000-a000-000000000002',
  STORY_3: 'c0000000-0000-4000-a000-000000000003',
  VER_1_1: 'd0000000-0000-4000-a000-000000000001',
  VER_1_2: 'd0000000-0000-4000-a000-000000000002',
  VER_1_3: 'd0000000-0000-4000-a000-000000000003',
  VER_2_1: 'd0000000-0000-4000-a000-000000000004',
} as const;

const TS = {
  T0: '2026-07-31T10:00:00Z',
  T1: '2026-07-31T10:05:00Z',
  T2: '2026-07-31T10:10:00Z',
  T3: '2026-07-31T10:15:00Z',
} as const;

// ── Data builders ──

function makeReadiness(overrides: Partial<GenerationReadinessView> = {}): GenerationReadinessView {
  return {
    sessionId: ID.SESSION,
    status: 'ready',
    confirmedCount: 5,
    aiSuggestedCount: 2,
    clarificationCount: 0,
    blockingReasons: [],
    ...overrides,
  };
}

function makeBatch(overrides: Partial<GenerationBatchView> = {}): GenerationBatchView {
  return {
    id: ID.BATCH_1,
    sessionId: ID.SESSION,
    status: 'completed',
    storyCount: 3,
    createdAt: TS.T1,
    ...overrides,
  };
}

function makeSummary(
  id: string,
  sessionId: string,
  overrides: Partial<UserStorySummaryView> = {},
): UserStorySummaryView {
  return {
    id,
    sessionId,
    storyNumber: 1,
    title: '未命名 Story',
    status: 'draft',
    adoptedVersionNumber: 1,
    containsAssumptions: false,
    createdAt: TS.T1,
    updatedAt: TS.T1,
    ...overrides,
  };
}

function makeDetail(
  id: string,
  sessionId: string,
  overrides: Partial<UserStoryDetailView> = {},
): UserStoryDetailView {
  return {
    id,
    sessionId,
    storyNumber: 1,
    title: '未命名 Story',
    status: 'draft',
    adoptedVersionNumber: 1,
    containsAssumptions: false,
    createdAt: TS.T1,
    updatedAt: TS.T1,
    adoptedVersionId: ID.VER_1_1,
    rowVersion: 1,
    ...overrides,
  };
}

function makeVersion(
  id: string,
  storyId: string,
  overrides: Partial<UserStoryVersionView> = {},
): UserStoryVersionView {
  return {
    id,
    storyId,
    versionNumber: 1,
    title: '用户登录功能',
    userRole: '普通用户',
    goal: '安全登录系统',
    businessValue: '保障账户安全',
    description: '用户通过用户名和密码登录系统',
    acceptanceCriteria: ['输入正确凭据后成功登录', '错误凭据显示提示'],
    businessRules: ['密码至少8位', '5次失败后锁定账户'],
    assumptions: [],
    dependencies: [],
    risks: [],
    priority: 'high',
    changeSource: 'ai_generated',
    changeReason: null,
    sourceBatchId: ID.BATCH_1,
    isAdopted: true,
    createdAt: TS.T1,
    ...overrides,
  };
}

function makeSourceRef(fieldName: string, overrides: Partial<UserStorySourceRefView> = {}): UserStorySourceRefView {
  return {
    fieldName,
    sourceType: 'project_document',
    displayLabel: '需求文档 §2.1',
    locator: 'req-doc-001',
    isInference: false,
    available: true,
    ...overrides,
  };
}

// ── Loader ──

export function loadStoryFixture(state: StoryMockState, scenario: string): void {
  switch (scenario) {
    case 'empty':
      break;

    case 'ready':
      state.readiness.set(ID.SESSION, makeReadiness());
      break;

    case 'partial':
      state.readiness.set(ID.SESSION, makeReadiness({
        status: 'partial',
        confirmedCount: 3,
        aiSuggestedCount: 3,
        clarificationCount: 1,
      }));
      break;

    case 'insufficient':
      state.readiness.set(ID.SESSION, makeReadiness({
        status: 'insufficient',
        confirmedCount: 1,
        aiSuggestedCount: 1,
        clarificationCount: 3,
        blockingReasons: [
          '已确认结论不足（仅 1 条）',
          '存在 3 条待澄清问题',
          '缺少用户角色和使用场景',
        ],
      }));
      break;

    case 'with-stories': {
      state.readiness.set(ID.SESSION, makeReadiness());
      state.batches.set(ID.SESSION, [makeBatch()]);
      const s1 = makeSummary(ID.STORY_1, ID.SESSION, { storyNumber: 1, title: '用户登录', status: 'draft' as const, adoptedVersionNumber: 3 });
      const s2 = makeSummary(ID.STORY_2, ID.SESSION, { storyNumber: 2, title: '权限管理', status: 'confirmed' as const, adoptedVersionNumber: 1 });
      const s3 = makeSummary(ID.STORY_3, ID.SESSION, { storyNumber: 3, title: '数据导出', status: 'draft' as const, adoptedVersionNumber: 1, containsAssumptions: true });
      state.stories.set(ID.SESSION, [s1, s2, s3]);
      state.storyDetails.set(ID.STORY_1, makeDetail(ID.STORY_1, ID.SESSION, { ...s1, adoptedVersionId: ID.VER_1_3, rowVersion: 3 }));
      state.storyDetails.set(ID.STORY_2, makeDetail(ID.STORY_2, ID.SESSION, { ...s2, adoptedVersionId: ID.VER_2_1, rowVersion: 1 }));
      state.storyDetails.set(ID.STORY_3, makeDetail(ID.STORY_3, ID.SESSION, { ...s3, adoptedVersionId: ID.VER_1_1, rowVersion: 1 }));
      // Story 1 has 3 versions
      state.versions.set(ID.STORY_1, [
        makeVersion(ID.VER_1_1, ID.STORY_1, { versionNumber: 1, title: '用户登录', changeSource: 'ai_generated', isAdopted: false, createdAt: TS.T0 }),
        makeVersion(ID.VER_1_2, ID.STORY_1, { versionNumber: 2, title: '用户登录（修订）', changeSource: 'user_edit', isAdopted: false, createdAt: TS.T1, changeReason: '补充OAuth支持', acceptanceCriteria: ['输入正确凭据后成功登录', '错误凭据显示提示', '支持OAuth2.0登录'] }),
        makeVersion(ID.VER_1_3, ID.STORY_1, { versionNumber: 3, title: '用户认证', changeSource: 'ai_generated', isAdopted: true, createdAt: TS.T2 }),
      ]);
      state.versionDetails.set(ID.VER_1_1, state.versions.get(ID.STORY_1)![0]);
      state.versionDetails.set(ID.VER_1_2, state.versions.get(ID.STORY_1)![1]);
      state.versionDetails.set(ID.VER_1_3, state.versions.get(ID.STORY_1)![2]);
      // Story 2 has 1 version
      state.versions.set(ID.STORY_2, [
        makeVersion(ID.VER_2_1, ID.STORY_2, { versionNumber: 1, title: '权限管理', isAdopted: true }),
      ]);
      state.versionDetails.set(ID.VER_2_1, state.versions.get(ID.STORY_2)![0]);
      // Story 3 has 1 version with assumptions
      state.versions.set(ID.STORY_3, [
        makeVersion(ID.VER_1_1, ID.STORY_3, { versionNumber: 1, title: '数据导出', isAdopted: true, assumptions: ['导出格式为CSV'], changeSource: 'ai_generated' }),
      ]);
      break;
    }

    case 'multi-version':
      state.readiness.set(ID.SESSION, makeReadiness());
      state.batches.set(ID.SESSION, [makeBatch()]);
      state.stories.set(ID.SESSION, [
        makeSummary(ID.STORY_1, ID.SESSION, { storyNumber: 1, title: '用户登录', adoptedVersionNumber: 3 }),
      ]);
      state.storyDetails.set(ID.STORY_1, makeDetail(ID.STORY_1, ID.SESSION, { storyNumber: 1, title: '用户登录', adoptedVersionNumber: 3, adoptedVersionId: ID.VER_1_3, rowVersion: 3 }));
      state.versions.set(ID.STORY_1, [
        makeVersion(ID.VER_1_1, ID.STORY_1, { versionNumber: 1, title: '用户登录 v1', isAdopted: false, createdAt: TS.T0 }),
        makeVersion(ID.VER_1_2, ID.STORY_1, { versionNumber: 2, title: '用户登录 v2', isAdopted: false, createdAt: TS.T1 }),
        makeVersion(ID.VER_1_3, ID.STORY_1, { versionNumber: 3, title: '用户登录 v3', isAdopted: true, createdAt: TS.T2 }),
      ]);
      state.versionDetails.set(ID.VER_1_1, state.versions.get(ID.STORY_1)![0]);
      state.versionDetails.set(ID.VER_1_2, state.versions.get(ID.STORY_1)![1]);
      state.versionDetails.set(ID.VER_1_3, state.versions.get(ID.STORY_1)![2]);
      break;

    case 'conflict':
      // Same as with-stories but the mock adapter will throw on row version mismatch
      loadStoryFixture(state, 'with-stories');
      break;
  }
}

// ── Source refs (static, not per-scenario) ──

export function getMockSourceRefs(_storyId: string): UserStorySourceRefView[] {
  void _storyId;
  return [
    makeSourceRef('title', { fieldName: 'title' }),
    makeSourceRef('description', { fieldName: 'description', sourceType: 'user_message', displayLabel: '用户输入：分析退款流程', locator: null }),
    makeSourceRef('acceptanceCriteria', { fieldName: 'acceptanceCriteria', sourceType: 'ai_inference', displayLabel: 'AI 推断', isInference: true, locator: null }),
    makeSourceRef('businessRules', { fieldName: 'businessRules', sourceType: 'project_document', displayLabel: '支付系统需求文档 §3.1', locator: 'doc-payment-v2.3' }),
  ];
}
