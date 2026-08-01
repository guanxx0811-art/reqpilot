import type { UserStoryAssistantApi, StoryEditInput } from './story-interface';
import type {
  GenerationReadinessView,
  GenerationBatchView,
  UserStorySummaryView,
  UserStoryDetailView,
  UserStoryVersionView,
  UserStoryFieldDiffView,
} from '../story-schemas';
import type { StoryMockState } from '../story-labels';
import { createEmptyStoryState } from '../story-labels';
import { loadStoryFixture } from './story-mock-fixtures';
import { StoryApiError } from './story-errors';

const MOCK_DELAY_MS = 150;

function delay(): Promise<void> {
  return new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
}

let _counter = 0;
function nextId(): string {
  _counter += 1;
  return `00000000-0000-4000-a000-${String(_counter).padStart(12, '0')}`;
}

function nowISO(): string {
  return '2026-07-31T11:00:00Z';
}

// ── Scenario type ──

export type StoryScenario =
  | 'empty'
  | 'ready'
  | 'partial'
  | 'insufficient'
  | 'with-stories'
  | 'multi-version'
  | 'conflict';

// ── Factory ──

export function createMockUserStoryAssistantApi(
  scenario?: StoryScenario,
): UserStoryAssistantApi {
  return new MockUserStoryAssistantApiImpl(scenario);
}

// ── Implementation ──

class MockUserStoryAssistantApiImpl implements UserStoryAssistantApi {
  private state: StoryMockState;
  private scenario: string | undefined;

  constructor(scenario?: StoryScenario) {
    this.state = createEmptyStoryState();
    this.scenario = scenario;
    if (scenario) {
      loadStoryFixture(this.state, scenario);
    }
  }

  private requireSession(_sessionId: string): void {
    void _sessionId;
    if (this.scenario === 'access-denied') {
      throw new StoryApiError('PROJECT_ACCESS_DENIED', '无权访问该项目');
    }
  }

  // ── Generation ──

  async getGenerationReadiness(
    sessionId: string,
  ): Promise<GenerationReadinessView> {
    await delay();
    this.requireSession(sessionId);
    const existing = this.state.readiness.get(sessionId);
    if (existing) return existing;
    // Default: ready
    return {
      sessionId,
      status: 'ready',
      confirmedCount: 3,
      aiSuggestedCount: 1,
      clarificationCount: 0,
      blockingReasons: [],
    };
  }

  async generateStories(
    sessionId: string,
    params?: { acknowledgePartial?: boolean },
  ): Promise<GenerationBatchView> {
    await delay();
    this.requireSession(sessionId);
    const readiness = this.state.readiness.get(sessionId);
    if (readiness?.status === 'insufficient') {
      throw new StoryApiError('SESSION_INSUFFICIENT', '信息不足，无法生成 User Stories');
    }
    if (readiness?.status === 'partial' && !params?.acknowledgePartial) {
      throw new StoryApiError('SESSION_NOT_READY', '请先确认未确认内容将作为假设带入');
    }
    // Create batch + stories
    const batch: GenerationBatchView = {
      id: nextId(),
      sessionId,
      status: 'completed',
      storyCount: 2,
      createdAt: nowISO(),
    };
    const existingBatches = this.state.batches.get(sessionId) ?? [];
    this.state.batches.set(sessionId, [...existingBatches, batch]);
    // Create 2 stories if none exist
    if (!this.state.stories.has(sessionId)) {
      const s1Id = nextId();
      const s2Id = nextId();
      const v1Id = nextId();
      const v2Id = nextId();
      const s1: UserStorySummaryView = {
        id: s1Id, sessionId, storyNumber: 1, title: '用户登录',
        status: 'draft', adoptedVersionNumber: 1, containsAssumptions: false,
        createdAt: nowISO(), updatedAt: nowISO(),
      };
      const s2: UserStorySummaryView = {
        id: s2Id, sessionId, storyNumber: 2, title: '权限管理',
        status: 'draft', adoptedVersionNumber: 1, containsAssumptions: false,
        createdAt: nowISO(), updatedAt: nowISO(),
      };
      this.state.stories.set(sessionId, [s1, s2]);
      this.state.storyDetails.set(s1Id, { ...s1, adoptedVersionId: v1Id, rowVersion: 1 });
      this.state.storyDetails.set(s2Id, { ...s2, adoptedVersionId: v2Id, rowVersion: 1 });
      this.state.versions.set(s1Id, [{
        id: v1Id, storyId: s1Id, versionNumber: 1, title: s1.title,
        userRole: '普通用户', goal: '安全登录', businessValue: '保障安全',
        description: '用户通过账号密码登录', acceptanceCriteria: ['成功登录', '错误提示'],
        businessRules: ['密码至少8位'], assumptions: [], dependencies: [], risks: [],
        priority: 'high', changeSource: 'ai_generated', changeReason: null,
        sourceBatchId: batch.id, isAdopted: true, createdAt: nowISO(),
      }]);
      this.state.versions.set(s2Id, [{
        id: v2Id, storyId: s2Id, versionNumber: 1, title: s2.title,
        userRole: '管理员', goal: '控制权限', businessValue: '数据安全',
        description: '管理员分配角色权限', acceptanceCriteria: ['角色分配', '权限检查'],
        businessRules: [], assumptions: [], dependencies: [], risks: [],
        priority: 'medium', changeSource: 'ai_generated', changeReason: null,
        sourceBatchId: batch.id, isAdopted: true, createdAt: nowISO(),
      }]);
    }
    return batch;
  }

  async listGenerationBatches(
    sessionId: string,
  ): Promise<GenerationBatchView[]> {
    await delay();
    this.requireSession(sessionId);
    return this.state.batches.get(sessionId) ?? [];
  }

  // ── Stories ──

  async listStories(sessionId: string): Promise<UserStorySummaryView[]> {
    await delay();
    this.requireSession(sessionId);
    return this.state.stories.get(sessionId) ?? [];
  }

  async getStory(storyId: string): Promise<UserStoryDetailView> {
    await delay();
    const detail = this.state.storyDetails.get(storyId);
    if (!detail) throw new StoryApiError('STORY_NOT_FOUND', 'Story 不存在');
    if (detail.status === 'discarded') {
      throw new StoryApiError('STORY_DISCARDED', 'Story 已废弃，只读');
    }
    return detail;
  }

  async confirmStory(
    storyId: string,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView> {
    await delay();
    const detail = this.state.storyDetails.get(storyId);
    if (!detail) throw new StoryApiError('STORY_NOT_FOUND', 'Story 不存在');
    if (detail.status === 'discarded') {
      throw new StoryApiError('STORY_DISCARDED', 'Story 已废弃，只读');
    }
    if (this.scenario === 'conflict' || detail.rowVersion !== expectedRowVersion) {
      throw new StoryApiError('STORY_ROW_VERSION_CONFLICT', '数据已被修改，已刷新', detail.rowVersion);
    }
    if (!detail.adoptedVersionId) {
      throw new StoryApiError('ADOPTED_VERSION_REQUIRED', '请先采用一个版本');
    }
    const updated: UserStoryDetailView = { ...detail, status: 'confirmed', rowVersion: detail.rowVersion + 1, updatedAt: nowISO() };
    this.state.storyDetails.set(storyId, updated);
    // Update in stories list too
    const sessionId = detail.sessionId;
    const list = this.state.stories.get(sessionId);
    if (list) {
      const idx = list.findIndex((s) => s.id === storyId);
      if (idx >= 0) list[idx] = { ...list[idx], status: 'confirmed' as const, updatedAt: updated.updatedAt };
    }
    return updated;
  }

  async discardStory(
    storyId: string,
    expectedRowVersion: number,
  ): Promise<void> {
    await delay();
    const detail = this.state.storyDetails.get(storyId);
    if (!detail) throw new StoryApiError('STORY_NOT_FOUND', 'Story 不存在');
    if (this.scenario === 'conflict' || detail.rowVersion !== expectedRowVersion) {
      throw new StoryApiError('STORY_ROW_VERSION_CONFLICT', '数据已被修改，已刷新', detail.rowVersion);
    }
    const updated: UserStoryDetailView = { ...detail, status: 'discarded', rowVersion: detail.rowVersion + 1, updatedAt: nowISO() };
    this.state.storyDetails.set(storyId, updated);
    const list = this.state.stories.get(detail.sessionId);
    if (list) {
      const idx = list.findIndex((s) => s.id === storyId);
      if (idx >= 0) list[idx] = { ...list[idx], status: 'discarded' as const, updatedAt: updated.updatedAt };
    }
  }

  // ── Versions ──

  async listStoryVersions(storyId: string): Promise<UserStoryVersionView[]> {
    await delay();
    return this.state.versions.get(storyId) ?? [];
  }

  async getStoryVersion(
    storyId: string,
    versionId: string,
  ): Promise<UserStoryVersionView> {
    await delay();
    const v = this.state.versionDetails.get(versionId);
    if (!v || v.storyId !== storyId) {
      throw new StoryApiError('VERSION_NOT_FOUND', '版本不存在');
    }
    return v;
  }

  async compareStoryVersions(
    storyId: string,
    leftVersionId: string,
    rightVersionId: string,
  ): Promise<UserStoryFieldDiffView[]> {
    await delay();
    const left = this.state.versionDetails.get(leftVersionId);
    const right = this.state.versionDetails.get(rightVersionId);
    if (!left || !right || left.storyId !== storyId || right.storyId !== storyId) {
      throw new StoryApiError('VERSION_NOT_FOUND', '版本不存在');
    }
    const diffs: UserStoryFieldDiffView[] = [];
    const fields = ['title', 'userRole', 'goal', 'businessValue', 'description', 'priority'] as const;
    for (const f of fields) {
      const lv = left[f] ?? '';
      const rv = right[f] ?? '';
      if (lv !== rv) {
        diffs.push({ fieldName: f, leftValue: String(lv), rightValue: String(rv), changeType: 'changed', leftIsAdopted: left.isAdopted, rightIsAdopted: right.isAdopted });
      }
    }
    // Array fields
    for (const arrField of ['acceptanceCriteria', 'businessRules', 'assumptions', 'dependencies', 'risks'] as const) {
      const lArr = left[arrField];
      const rArr = right[arrField];
      const lSet = new Set(lArr);
      const rSet = new Set(rArr);
      for (const item of rArr) {
        if (!lSet.has(item)) {
          diffs.push({ fieldName: arrField, leftValue: null, rightValue: item, changeType: 'added', leftIsAdopted: left.isAdopted, rightIsAdopted: right.isAdopted });
        }
      }
      for (const item of lArr) {
        if (!rSet.has(item)) {
          diffs.push({ fieldName: arrField, leftValue: item, rightValue: null, changeType: 'removed', leftIsAdopted: left.isAdopted, rightIsAdopted: right.isAdopted });
        }
      }
    }
    return diffs;
  }

  // ── Adoption ──

  async adoptStoryVersion(
    storyId: string,
    versionId: string,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView> {
    await delay();
    const detail = this.state.storyDetails.get(storyId);
    if (!detail) throw new StoryApiError('STORY_NOT_FOUND', 'Story 不存在');
    if (detail.status === 'discarded') {
      throw new StoryApiError('STORY_DISCARDED', 'Story 已废弃，只读');
    }
    if (this.scenario === 'conflict' || detail.rowVersion !== expectedRowVersion) {
      throw new StoryApiError('STORY_ROW_VERSION_CONFLICT', '数据已被修改，已刷新', detail.rowVersion);
    }
    if (detail.adoptedVersionId === versionId) {
      throw new StoryApiError('ALREADY_ADOPTED', '已是当前采用版本');
    }
    const v = this.state.versionDetails.get(versionId);
    if (!v || v.storyId !== storyId) {
      throw new StoryApiError('VERSION_NOT_FOUND', '版本不存在');
    }
    // Update version flags
    const versions = this.state.versions.get(storyId) ?? [];
    for (const ver of versions) {
      ver.isAdopted = ver.id === versionId;
    }
    const updated: UserStoryDetailView = {
      ...detail, adoptedVersionId: versionId, adoptedVersionNumber: v.versionNumber,
      rowVersion: detail.rowVersion + 1, updatedAt: nowISO(),
    };
    this.state.storyDetails.set(storyId, updated);
    const list = this.state.stories.get(detail.sessionId);
    if (list) {
      const idx = list.findIndex((s) => s.id === storyId);
      if (idx >= 0) list[idx] = { ...list[idx], adoptedVersionNumber: v.versionNumber, updatedAt: updated.updatedAt };
    }
    return updated;
  }

  // ── Edit ──

  async editStory(
    storyId: string,
    data: StoryEditInput,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView> {
    await delay();
    const detail = this.state.storyDetails.get(storyId);
    if (!detail) throw new StoryApiError('STORY_NOT_FOUND', 'Story 不存在');
    if (detail.status === 'discarded') {
      throw new StoryApiError('STORY_DISCARDED', 'Story 已废弃，只读');
    }
    if (this.scenario === 'conflict' || detail.rowVersion !== expectedRowVersion) {
      throw new StoryApiError('STORY_ROW_VERSION_CONFLICT', '数据已被修改，已刷新', detail.rowVersion);
    }
    // Create new version
    const existingVersions = this.state.versions.get(storyId) ?? [];
    const newVersionNumber = existingVersions.length + 1;
    const newVersionId = nextId();
    const newVersion: UserStoryVersionView = {
      id: newVersionId, storyId, versionNumber: newVersionNumber,
      title: data.title,
      userRole: data.userRole ?? null,
      goal: data.goal ?? null,
      businessValue: data.businessValue ?? null,
      description: data.description ?? null,
      acceptanceCriteria: data.acceptanceCriteria ?? [],
      businessRules: data.businessRules ?? [],
      assumptions: data.assumptions ?? [],
      dependencies: data.dependencies ?? [],
      risks: data.risks ?? [],
      priority: data.priority ?? null,
      changeSource: 'user_edit',
      changeReason: null,
      sourceBatchId: null,
      isAdopted: data.adoptAfterSave ?? false,
      createdAt: nowISO(),
    };
    this.state.versions.set(storyId, [...existingVersions, newVersion]);
    this.state.versionDetails.set(newVersionId, newVersion);
    // Update detail
    const updated: UserStoryDetailView = {
      ...detail,
      title: data.title,
      containsAssumptions: (data.assumptions?.length ?? 0) > 0,
      rowVersion: detail.rowVersion + 1,
      updatedAt: nowISO(),
    };
    if (data.adoptAfterSave) {
      updated.adoptedVersionId = newVersionId;
      updated.adoptedVersionNumber = newVersionNumber;
      for (const ver of existingVersions) ver.isAdopted = false;
    }
    this.state.storyDetails.set(storyId, updated);
    const list = this.state.stories.get(detail.sessionId);
    if (list) {
      const idx = list.findIndex((s) => s.id === storyId);
      if (idx >= 0) list[idx] = { ...list[idx], title: data.title, containsAssumptions: updated.containsAssumptions, adoptedVersionNumber: updated.adoptedVersionNumber ?? list[idx].adoptedVersionNumber, updatedAt: updated.updatedAt };
    }
    return updated;
  }
}
