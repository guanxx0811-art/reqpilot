/** UserStoryAssistantApi HTTP Adapter — 真实后端集成 */

import { v4 as uuidv4 } from 'uuid';
import { ApiError, ConnectionError, UnexpectedResponse, apiClient } from '@/api/client';
import type { UserStoryAssistantApi, StoryEditInput } from './story-interface';
import type {
  GenerationReadinessView,
  GenerationBatchView,
  UserStorySummaryView,
  UserStoryDetailView,
  UserStoryVersionView,
  UserStoryFieldDiffView,
  StoryErrorCode,
} from '../story-schemas';
import { mapKeysToCamel } from './dto-mapper';
import { StoryApiError } from './story-errors';
// session_id getter is injected by StoryApiProvider via setSessionIdGetter()

// ── Error mapping ──

function mapStoryHttpError(status: number, detail?: string): StoryErrorCode {
  const d = (detail ?? '').toLowerCase();
  if (status === 404) {
    if (d.includes('session')) return 'SESSION_NOT_FOUND';
    if (d.includes('version')) return 'VERSION_NOT_FOUND';
    if (d.includes('story')) return 'STORY_NOT_FOUND';
    return 'STORY_NOT_FOUND';
  }
  if (status === 409) {
    if (d.includes('row_version') || d.includes('row version')) return 'STORY_ROW_VERSION_CONFLICT';
    if (d.includes('discarded')) return 'STORY_DISCARDED';
    if (d.includes('adopted')) return 'ADOPTED_VERSION_REQUIRED';
    if (d.includes('already confirmed')) return 'STORY_ROW_VERSION_CONFLICT';
    if (d.includes('wrong story')) return 'VERSION_WRONG_STORY';
    if (d.includes('active') || d.includes('already active')) return 'GENERATION_ALREADY_ACTIVE';
    return 'STORY_ROW_VERSION_CONFLICT';
  }
  if (status === 422) {
    if (d.includes('insufficient') || d.includes('block')) return 'SESSION_INSUFFICIENT';
    if (d.includes('not ready') || d.includes('acknowledgement')) return 'SESSION_NOT_READY';
    if (d.includes('empty') || d.includes('invalid') || d.includes('output')) return 'SESSION_NOT_READY';
    return 'SESSION_NOT_READY';
  }
  if (status === 403) {
    return 'TEMPORARY_SESSION';
  }
  return 'STORY_NOT_FOUND';
}

function throwStoryError(status: number, detail?: string): never {
  const code = mapStoryHttpError(status, detail);
  throw new StoryApiError(code, detail ?? `HTTP ${status}`, undefined);
}

function handleStoryError(e: unknown): never {
  if (e instanceof ConnectionError || e instanceof UnexpectedResponse) throw e;
  if (e instanceof ApiError) throwStoryError(e.httpStatus, e.detail);
  throw e;
}

// ── DTO mappers ──

/** readiness 三态映射：仅接受已知后端枚举值，未知值抛出 */
function mapReadiness(raw: Record<string, unknown>): GenerationReadinessView {
  const r = mapKeysToCamel<Record<string, unknown>>(raw);
  const readiness = String(r.readiness ?? '');
  const canGenerate = r.canGenerate === true;

  let status: 'ready' | 'partial' | 'insufficient';
  if (readiness === 'ready' && canGenerate) {
    status = 'ready';
  } else if (readiness === 'partial') {
    status = 'partial';
  } else if (readiness === 'insufficient') {
    status = 'insufficient';
  } else if (!canGenerate) {
    // Backend may omit readiness string when can_generate=false
    status = 'insufficient';
  } else {
    throw new UnexpectedResponse(
      `Unknown readiness value from backend: readiness=${readiness}, can_generate=${canGenerate}`,
    );
  }

  return {
    sessionId: String(r.sessionId ?? ''),
    status,
    confirmedCount: typeof r.confirmedCount === 'number' ? r.confirmedCount : 0,
    aiSuggestedCount: typeof r.aiSuggestedCount === 'number' ? r.aiSuggestedCount : 0,
    clarificationCount: typeof r.clarificationCount === 'number' ? r.clarificationCount : 0,
    blockingReasons: Array.isArray(r.blockingReasons) ? r.blockingReasons.map(String) : [],
  };
}

function mapBatch(raw: Record<string, unknown>): GenerationBatchView {
  const b = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(b.id ?? ''),
    sessionId: String(b.sessionId ?? ''),
    status: String(b.status ?? 'completed') as GenerationBatchView['status'],
    storyCount: typeof b.storyCount === 'number' ? b.storyCount : 0,
    createdAt: String(b.createdAt ?? new Date().toISOString()),
  };
}

function mapStorySummary(
  raw: Record<string, unknown>,
  title?: string,
  adoptedVersionNumber?: number | null,
): UserStorySummaryView {
  const s = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(s.id ?? ''),
    sessionId: String(s.sessionId ?? ''),
    storyNumber: typeof s.storyNumber === 'number' ? s.storyNumber : 0,
    title: title ?? `Story #${s.storyNumber ?? '?'}`,
    status: String(s.status ?? 'draft') as UserStorySummaryView['status'],
    adoptedVersionNumber: adoptedVersionNumber ?? null,
    containsAssumptions: s.containsAssumptions === true,
    createdAt: String(s.createdAt ?? new Date().toISOString()),
    updatedAt: String(s.updatedAt ?? new Date().toISOString()),
  };
}

function mapStoryDetail(
  raw: Record<string, unknown>,
  title?: string,
  adoptedVersionNumber?: number | null,
): UserStoryDetailView {
  const s = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(s.id ?? ''),
    sessionId: String(s.sessionId ?? ''),
    storyNumber: typeof s.storyNumber === 'number' ? s.storyNumber : 0,
    title: title ?? `Story #${s.storyNumber ?? '?'}`,
    status: String(s.status ?? 'draft') as UserStoryDetailView['status'],
    adoptedVersionNumber: adoptedVersionNumber ?? null,
    containsAssumptions: s.containsAssumptions === true,
    adoptedVersionId: s.adoptedVersionId ? String(s.adoptedVersionId) : null,
    rowVersion: typeof s.rowVersion === 'number' ? s.rowVersion : 1,
    createdAt: String(s.createdAt ?? new Date().toISOString()),
    updatedAt: String(s.updatedAt ?? new Date().toISOString()),
  };
}

function mapVersion(raw: Record<string, unknown>): UserStoryVersionView {
  const v = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(v.id ?? ''),
    storyId: String(v.storyId ?? ''),
    versionNumber: typeof v.versionNumber === 'number' ? v.versionNumber : 1,
    title: String(v.title ?? ''),
    userRole: v.userRole ? String(v.userRole) : null,
    goal: v.goal ? String(v.goal) : null,
    businessValue: v.businessValue ? String(v.businessValue) : null,
    description: v.description ? String(v.description) : null,
    acceptanceCriteria: Array.isArray(v.acceptanceCriteria) ? v.acceptanceCriteria.map(String) : [],
    businessRules: Array.isArray(v.businessRules) ? v.businessRules.map(String) : [],
    assumptions: Array.isArray(v.assumptions) ? v.assumptions.map(String) : [],
    dependencies: Array.isArray(v.dependencies) ? v.dependencies.map(String) : [],
    risks: Array.isArray(v.risks) ? v.risks.map(String) : [],
    priority: v.priority ? String(v.priority) : null,
    changeSource: String(v.changeSource ?? 'ai_generated') as UserStoryVersionView['changeSource'],
    changeReason: v.changeReason ? String(v.changeReason) : null,
    sourceBatchId: v.sourceBatchId ? String(v.sourceBatchId) : null,
    isAdopted: v.isAdopted === true,
    createdAt: String(v.createdAt ?? new Date().toISOString()),
  };
}

// ── Client-side version diff ──
// 后端 /versions/compare 路由存在注册顺序问题（被 {version_id} 先匹配），
// 前端改为直接拉取两个版本数据并在客户端比较。

interface DiffFieldDef {
  key: string;
  label: string;
  /** 将字段值序列化为可比较的字符串 */
  serialize: (v: unknown) => string;
}

const DIFF_FIELDS: DiffFieldDef[] = [
  { key: 'title', label: '标题', serialize: (v) => String(v ?? '') },
  { key: 'userRole', label: '用户角色', serialize: (v) => String(v ?? '') },
  { key: 'goal', label: '目标', serialize: (v) => String(v ?? '') },
  { key: 'businessValue', label: '商业价值', serialize: (v) => String(v ?? '') },
  { key: 'description', label: '描述', serialize: (v) => String(v ?? '') },
  {
    key: 'acceptanceCriteria',
    label: '验收标准',
    serialize: (v) => (Array.isArray(v) ? v.join('\n') : String(v ?? '')),
  },
  {
    key: 'businessRules',
    label: '业务规则',
    serialize: (v) => (Array.isArray(v) ? v.join('\n') : String(v ?? '')),
  },
  {
    key: 'assumptions',
    label: '假设',
    serialize: (v) => (Array.isArray(v) ? v.join('\n') : String(v ?? '')),
  },
  {
    key: 'dependencies',
    label: '依赖',
    serialize: (v) => (Array.isArray(v) ? v.join('\n') : String(v ?? '')),
  },
  {
    key: 'risks',
    label: '风险',
    serialize: (v) => (Array.isArray(v) ? v.join('\n') : String(v ?? '')),
  },
  { key: 'priority', label: '优先级', serialize: (v) => String(v ?? '') },
];

function computeClientDiff(
  left: Record<string, unknown>,
  right: Record<string, unknown>,
): UserStoryFieldDiffView[] {
  const diffs: UserStoryFieldDiffView[] = [];
  const leftIsAdopted = left.isAdopted === true;
  const rightIsAdopted = right.isAdopted === true;

  for (const def of DIFF_FIELDS) {
    const leftRaw = left[def.key];
    const rightRaw = right[def.key];
    const leftStr = def.serialize(leftRaw);
    const rightStr = def.serialize(rightRaw);

    if (leftStr === rightStr) continue;

    diffs.push({
      fieldName: def.label,
      leftValue: leftStr || null,
      rightValue: rightStr || null,
      changeType: !leftStr ? 'added' : !rightStr ? 'removed' : 'changed',
      leftIsAdopted,
      rightIsAdopted,
    });
  }

  return diffs;
}

// ── Implementation ──

export class HttpUserStoryAssistantApi implements UserStoryAssistantApi {
  private basePath = '/brainstorm';
  private _sessionIdGetter: (() => string) | null = null;

  /**
   * 由 StoryApiProvider 在创建 adapter 时注入。
   * getter 内部读取 Provider 持有的 ref，始终返回最新的 active session ID。
   */
  setSessionIdGetter(getter: () => string): void {
    this._sessionIdGetter = getter;
  }

  private activeSessionId(): string {
    if (!this._sessionIdGetter) {
      throw new StoryApiError(
        'SESSION_NOT_FOUND',
        'Session getter 未注入，请确认 StoryApiProvider 已正确配置',
      );
    }
    return this._sessionIdGetter();
  }

  // ── Generation ──

  async getGenerationReadiness(sessionId: string): Promise<GenerationReadinessView> {
    const path = `${this.basePath}/sessions/${sessionId}/story-generation-readiness`;
    try {
      const raw = await apiClient.get<unknown>(path);
      return mapReadiness(raw as Record<string, unknown>);
    } catch (e) {
      handleStoryError(e);
    }
  }

  async generateStories(
    sessionId: string,
    params?: { acknowledgePartial?: boolean },
  ): Promise<GenerationBatchView> {
    const path = `${this.basePath}/sessions/${sessionId}/stories/generate`;
    const body = {
      generation_kind: 'initial',
      request_id: uuidv4(),
      generation_intent_id: uuidv4(),
      user_acknowledgment: params?.acknowledgePartial ?? false,
    };
    try {
      const raw = await apiClient.post<unknown>(path, body);
      return mapBatch(raw as Record<string, unknown>);
    } catch (e) {
      handleStoryError(e);
    }
  }

  async listGenerationBatches(sessionId: string): Promise<GenerationBatchView[]> {
    const path = `${this.basePath}/sessions/${sessionId}/batches`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      return (raw as Array<Record<string, unknown>>).map(mapBatch);
    } catch (e) {
      handleStoryError(e);
    }
  }

  // ── Stories ──

  async listStories(sessionId: string): Promise<UserStorySummaryView[]> {
    const path = `${this.basePath}/sessions/${sessionId}/stories`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      const stories = raw as Array<Record<string, unknown>>;

      const enriched = await Promise.all(
        stories.map(async (story) => {
          const s = mapKeysToCamel<Record<string, unknown>>(story);
          const storyId = String(s.id ?? '');

          let title: string | undefined;
          let adoptedVersionNumber: number | null = null;

          const adoptedVersionId = s.adoptedVersionId ? String(s.adoptedVersionId) : null;
          if (adoptedVersionId) {
            try {
              const vPath = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions/${adoptedVersionId}`;
              const vRaw = await apiClient.get<Record<string, unknown>>(vPath);
              const ver = mapKeysToCamel<Record<string, unknown>>(vRaw);
              title = String(ver.title ?? '');
              adoptedVersionNumber = typeof ver.versionNumber === 'number' ? ver.versionNumber : null;
            } catch {
              // fallback
            }
          }

          if (!title) {
            try {
              const versionsPath = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions`;
              const versionsRaw = await apiClient.get<unknown[]>(versionsPath);
              const versions = versionsRaw as Array<Record<string, unknown>>;
              if (versions.length > 0) {
                const latest = mapKeysToCamel<Record<string, unknown>>(versions[0]);
                title = String(latest.title ?? '');
                if (adoptedVersionNumber === null && latest.versionNumber != null) {
                  adoptedVersionNumber = typeof latest.versionNumber === 'number' ? latest.versionNumber : null;
                }
              }
            } catch {
              // fallback
            }
          }

          return mapStorySummary(story, title, adoptedVersionNumber);
        }),
      );

      return enriched;
    } catch (e) {
      handleStoryError(e);
    }
  }

  async getStory(storyId: string): Promise<UserStoryDetailView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}`;
    try {
      const raw = await apiClient.get<unknown>(path);
      const story = raw as Record<string, unknown>;

      let title: string | undefined;
      let adoptedVersionNumber: number | null = null;
      const s = mapKeysToCamel<Record<string, unknown>>(story);
      const adoptedVersionId = s.adoptedVersionId ? String(s.adoptedVersionId) : null;

      if (adoptedVersionId) {
        try {
          const vPath = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions/${adoptedVersionId}`;
          const vRaw = await apiClient.get<Record<string, unknown>>(vPath);
          const ver = mapKeysToCamel<Record<string, unknown>>(vRaw);
          title = String(ver.title ?? '');
          adoptedVersionNumber = typeof ver.versionNumber === 'number' ? ver.versionNumber : null;
        } catch {
          // fallback
        }
      }

      return mapStoryDetail(story, title, adoptedVersionNumber);
    } catch (e) {
      handleStoryError(e);
    }
  }

  async confirmStory(storyId: string, expectedRowVersion: number): Promise<UserStoryDetailView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/confirm`;
    try {
      const raw = await apiClient.post<unknown>(path, { expected_row_version: expectedRowVersion });
      return mapStoryDetail(raw as Record<string, unknown>);
    } catch (e) {
      handleStoryError(e);
    }
  }

  async discardStory(storyId: string, expectedRowVersion: number): Promise<void> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}`;
    try {
      await apiClient.del(path, { expected_row_version: expectedRowVersion });
    } catch (e) {
      handleStoryError(e);
    }
  }

  // ── Versions ──

  async listStoryVersions(storyId: string): Promise<UserStoryVersionView[]> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions`;
    try {
      const raw = await apiClient.get<unknown[]>(path);
      return (raw as Array<Record<string, unknown>>).map(mapVersion);
    } catch (e) {
      handleStoryError(e);
    }
  }

  async getStoryVersion(storyId: string, versionId: string): Promise<UserStoryVersionView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions/${versionId}`;
    try {
      const raw = await apiClient.get<unknown>(path);
      return mapVersion(raw as Record<string, unknown>);
    } catch (e) {
      handleStoryError(e);
    }
  }

  async compareStoryVersions(
    storyId: string,
    leftVersionId: string,
    rightVersionId: string,
  ): Promise<UserStoryFieldDiffView[]> {
    const sessionId = this.activeSessionId();

    const fetchVersion = async (versionId: string): Promise<Record<string, unknown>> => {
      const vPath = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions/${versionId}`;
      const vRaw = await apiClient.get<Record<string, unknown>>(vPath);
      return mapKeysToCamel<Record<string, unknown>>(vRaw);
    };

    try {
      const [left, right] = await Promise.all([
        fetchVersion(leftVersionId),
        fetchVersion(rightVersionId),
      ]);

      return computeClientDiff(left, right);
    } catch (e) {
      handleStoryError(e);
    }
  }

  // ── Adoption ──

  async adoptStoryVersion(
    storyId: string,
    versionId: string,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/versions/${versionId}/adopt`;
    try {
      const raw = await apiClient.post<unknown>(path, { expected_row_version: expectedRowVersion });
      return mapStoryDetail(raw as Record<string, unknown>);
    } catch (e) {
      handleStoryError(e);
    }
  }

  // ── Edit ──

  async editStory(
    storyId: string,
    data: StoryEditInput,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}`;

    const body: Record<string, unknown> = {
      title: data.title,
      user_role: data.userRole ?? '',
      goal: data.goal ?? '',
      business_value: data.businessValue ?? '',
      description: data.description ?? '',
      acceptance_criteria: data.acceptanceCriteria ?? [],
      business_rules: data.businessRules ?? [],
      assumptions: data.assumptions ?? [],
      dependencies: data.dependencies ?? [],
      risks: data.risks ?? [],
      priority: data.priority ?? null,
      expected_row_version: expectedRowVersion,
      adopt_immediately: data.adoptAfterSave ?? false,
    };

    try {
      await apiClient.patch<unknown>(path, body);
      const storyRaw = await apiClient.get<unknown>(
        `${this.basePath}/sessions/${sessionId}/stories/${storyId}`,
      );
      return mapStoryDetail(storyRaw as Record<string, unknown>);
    } catch (e) {
      handleStoryError(e);
    }
  }
}
