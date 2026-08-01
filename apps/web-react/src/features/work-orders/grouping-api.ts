/**
 * WorkOrderGroupingApi — 独立 API 接口，不扩展现有 BrainstormAssistantApi、
 * UserStoryAssistantApi 或 UserStoryExportApi。
 *
 * Phase 10B1-F3：User Story → WorkOrder 分组预览与创建。
 */

import { v4 as uuidv4 } from 'uuid';
import { apiClient, ApiError, ConnectionError } from '@/api/client';
import { mapKeysToCamel } from '@/features/ai-assistant/api/dto-mapper';
import type {
  WorkOrderGroupingPreview,
  WorkOrderGroupingConfirmRequest,
  WorkOrderGroupingConfirm,
  WorkOrderStorySnapshot,
  GroupingErrorCode,
} from './grouping-schemas';
import { GroupingApiError } from './grouping-schemas';

// ── Interface ──

export interface WorkOrderGroupingApi {
  previewWorkOrderGrouping(
    sessionId: string,
    storyIds: string[],
  ): Promise<WorkOrderGroupingPreview>;

  confirmWorkOrderGrouping(
    sessionId: string,
    request: WorkOrderGroupingConfirmRequest,
  ): Promise<WorkOrderGroupingConfirm>;

  fetchWorkOrderStorySnapshots(
    workOrderId: string,
  ): Promise<WorkOrderStorySnapshot[]>;
}

// ── Error Mapping ──

function mapGroupingHttpError(status: number, detail?: string): GroupingErrorCode {
  const d = (detail ?? '').toLowerCase();
  if (status === 403) {
    return 'TEMPORARY_SESSION';
  }
  if (status === 404) {
    if (d.includes('session')) return 'SESSION_NOT_FOUND';
    return 'SESSION_NOT_FOUND';
  }
  if (status === 409) {
    if (d.includes('fingerprint') || d.includes('stale')) return 'STALE_PREVIEW';
    if (d.includes('already') || d.includes('used') || d.includes('snapshot'))
      return 'STORY_ALREADY_USED';
    if (d.includes('request') || d.includes('payload') || d.includes('conflict'))
      return 'REQUEST_CONFLICT';
    return 'STALE_PREVIEW';
  }
  if (status === 422) {
    return 'INELIGIBLE_STORIES';
  }
  return 'UNEXPECTED_ERROR';
}

function throwGroupingError(status: number, detail?: string): never {
  const code = mapGroupingHttpError(status, detail);
  throw new GroupingApiError(code, detail ?? `HTTP ${status}`);
}

function handleGroupingError(e: unknown): never {
  if (e instanceof GroupingApiError) throw e;
  if (e instanceof ConnectionError) {
    throw new GroupingApiError('NETWORK_ERROR', '网络异常，无法连接服务器');
  }
  if (e instanceof ApiError) {
    throwGroupingError(e.httpStatus, e.detail);
  }
  throw new GroupingApiError('UNEXPECTED_ERROR', String(e));
}

// ── DTO Mappers (snake_case backend → camelCase frontend) ──

function mapGroupingPreview(raw: Record<string, unknown>): WorkOrderGroupingPreview {
  const r = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    sessionId: String(r.sessionId ?? ''),
    projectId: String(r.projectId ?? ''),
    selectedStoryIds: Array.isArray(r.selectedStoryIds)
      ? r.selectedStoryIds.map(String)
      : [],
    strategy: String(r.strategy ?? 'one_story_per_work_order'),
    groups: Array.isArray(r.groups)
      ? r.groups.map((g: unknown) => mapGroupPreview(g as Record<string, unknown>))
      : [],
    warnings: Array.isArray(r.warnings) ? r.warnings.map(String) : [],
    sourceFingerprint: String(r.sourceFingerprint ?? ''),
    generatedAt: String(r.generatedAt ?? new Date().toISOString()),
  };
}

function mapGroupPreview(raw: Record<string, unknown>): WorkOrderGroupingPreview['groups'][number] {
  const g = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    groupKey: String(g.groupKey ?? ''),
    suggestedTitle: String(g.suggestedTitle ?? ''),
    suggestedDescription: String(g.suggestedDescription ?? ''),
    storyIds: Array.isArray(g.storyIds) ? g.storyIds.map(String) : [],
    storySummaries: Array.isArray(g.storySummaries)
      ? g.storySummaries.map((s: unknown) => mapStorySummary(s as Record<string, unknown>))
      : [],
    acceptanceCriteriaPreview: Array.isArray(g.acceptanceCriteriaPreview)
      ? g.acceptanceCriteriaPreview.map(String)
      : [],
    assumptionsWarning: g.assumptionsWarning === true,
    sourceVersionIds: Array.isArray(g.sourceVersionIds)
      ? g.sourceVersionIds.map(String)
      : [],
  };
}

function mapStorySummary(raw: Record<string, unknown>) {
  const s = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    storyId: String(s.storyId ?? ''),
    storyNumber: typeof s.storyNumber === 'number' ? s.storyNumber : 0,
    title: String(s.title ?? ''),
    status: String(s.status ?? ''),
    adoptedVersionId: String(s.adoptedVersionId ?? ''),
    versionNumber: typeof s.versionNumber === 'number' ? s.versionNumber : 0,
    containsAssumptions: s.containsAssumptions === true,
  };
}

function mapGroupingConfirm(raw: Record<string, unknown>): WorkOrderGroupingConfirm {
  const r = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    requestId: String(r.requestId ?? ''),
    createdWorkOrders: Array.isArray(r.createdWorkOrders)
      ? r.createdWorkOrders.map((m: unknown) => {
          const item = mapKeysToCamel<Record<string, unknown>>(m as Record<string, unknown>);
          return {
            groupKey: String(item.groupKey ?? ''),
            workOrderId: String(item.workOrderId ?? ''),
            storyIds: Array.isArray(item.storyIds) ? item.storyIds.map(String) : [],
          };
        })
      : [],
    snapshotCount: typeof r.snapshotCount === 'number' ? r.snapshotCount : 0,
    isReplay: r.isReplay === true,
  };
}

function mapStorySnapshot(raw: Record<string, unknown>): WorkOrderStorySnapshot {
  const s = mapKeysToCamel<Record<string, unknown>>(raw);
  return {
    id: String(s.id ?? ''),
    workOrderId: String(s.workOrderId ?? ''),
    storyId: String(s.storyId ?? ''),
    storyVersionId: String(s.storyVersionId ?? ''),
    storyNumber: typeof s.storyNumber === 'number' ? s.storyNumber : 0,
    snapshotSchemaVersion: typeof s.snapshotSchemaVersion === 'number' ? s.snapshotSchemaVersion : 1,
    title: String(s.title ?? ''),
    versionNumber: typeof s.versionNumber === 'number' ? s.versionNumber : 0,
    snapshotChecksum: String(s.snapshotChecksum ?? ''),
    containsAssumptions: s.containsAssumptions === true,
    sourceRefCount: typeof s.sourceRefCount === 'number' ? s.sourceRefCount : 0,
    createdAt: s.createdAt ? String(s.createdAt) : null,
  };
}

// ── HTTP Implementation ──

export class HttpWorkOrderGroupingApi implements WorkOrderGroupingApi {
  async previewWorkOrderGrouping(
    sessionId: string,
    storyIds: string[],
  ): Promise<WorkOrderGroupingPreview> {
    try {
      const raw = await apiClient.post<unknown>(
        `/brainstorm/sessions/${sessionId}/work-order-grouping/preview`,
        {
          story_ids: storyIds,
          strategy: 'one_story_per_work_order',
        },
      );
      return mapGroupingPreview(raw as Record<string, unknown>);
    } catch (e) {
      handleGroupingError(e);
    }
  }

  async confirmWorkOrderGrouping(
    sessionId: string,
    request: WorkOrderGroupingConfirmRequest,
  ): Promise<WorkOrderGroupingConfirm> {
    const body: Record<string, unknown> = {
      request_id: request.requestId,
      expected_source_fingerprint: request.expectedSourceFingerprint,
      groups: request.groups.map((g) => ({
        group_key: g.groupKey,
        name: g.name,
        original_requirement: g.originalRequirement,
        background: g.background ?? null,
        ai_review_goal: g.aiReviewGoal ?? null,
        user_business_version: g.userBusinessVersion ?? null,
        story_ids: g.storyIds,
      })),
    };
    try {
      const raw = await apiClient.post<unknown>(
        `/brainstorm/sessions/${sessionId}/work-orders/from-stories`,
        body,
      );
      return mapGroupingConfirm(raw as Record<string, unknown>);
    } catch (e) {
      handleGroupingError(e);
    }
  }

  async fetchWorkOrderStorySnapshots(
    workOrderId: string,
  ): Promise<WorkOrderStorySnapshot[]> {
    try {
      const raw = await apiClient.get<unknown[]>(
        `/work-orders/${workOrderId}/story-snapshots`,
      );
      return (raw as Array<Record<string, unknown>>).map(mapStorySnapshot);
    } catch (e) {
      handleGroupingError(e);
    }
  }
}

// ── Mock Scenarios ──

export type GroupingMockScenario =
  | 'normal-2-stories'
  | 'single-story'
  | 'temporary-session'
  | 'stale-preview'
  | 'story-already-used'
  | 'network-error';

const MOCK_DELAY_MS = 150;

function delay(): Promise<void> {
  return new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
}

function mockPreviewNormal(
  storyIds: string[],
): WorkOrderGroupingPreview {
  const groups = storyIds.map((sid, i) => ({
    groupKey: `story-${sid}`,
    suggestedTitle: `WorkOrder from Story #${i + 1}`,
    suggestedDescription: `需求描述基于 Story #${i + 1} 的内容`,
    storyIds: [sid],
    storySummaries: [
      {
        storyId: sid,
        storyNumber: i + 1,
        title: `Story #${i + 1} 标题`,
        status: 'confirmed',
        adoptedVersionId: `00000000-0000-4000-a000-${String(i + 1).padStart(12, '0')}`,
        versionNumber: 3,
        containsAssumptions: i === 0,
      },
    ],
    acceptanceCriteriaPreview: [
      `验收标准 ${i + 1}-1`,
      `验收标准 ${i + 1}-2`,
    ],
    assumptionsWarning: i === 0,
    sourceVersionIds: [`00000000-0000-4000-a000-${String(i + 1).padStart(12, '0')}`],
  }));

  return {
    sessionId: '00000000-0000-4000-a000-000000000001',
    projectId: '00000000-0000-4000-a000-000000000002',
    selectedStoryIds: storyIds,
    strategy: 'one_story_per_work_order',
    groups,
    warnings: [],
    sourceFingerprint: 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6a7b8c9d0e1f2a3b4c5d6a7b8c9d0',
    generatedAt: new Date().toISOString(),
  };
}

function mockConfirmNormal(
  requestId: string,
  groups: WorkOrderGroupingConfirmRequest['groups'],
): WorkOrderGroupingConfirm {
  return {
    requestId,
    createdWorkOrders: groups.map((g) => ({
      groupKey: g.groupKey,
      workOrderId: uuidv4(),
      storyIds: g.storyIds,
    })),
    snapshotCount: groups.length,
    isReplay: false,
  };
}

function mockSnapshots(workOrderId: string): WorkOrderStorySnapshot[] {
  return [
    {
      id: uuidv4(),
      workOrderId,
      storyId: uuidv4(),
      storyVersionId: uuidv4(),
      storyNumber: 1,
      snapshotSchemaVersion: 1,
      title: 'Story 快照标题',
      versionNumber: 3,
      snapshotChecksum: 'sha256-mock-checksum',
      containsAssumptions: false,
      sourceRefCount: 5,
      createdAt: new Date().toISOString(),
    },
  ];
}

// ── Mock Implementation ──

export class MockWorkOrderGroupingApi implements WorkOrderGroupingApi {
  private _previewOk: boolean;
  private _confirmError: GroupingErrorCode | null;
  private _fingerprint: string;

  constructor(scenario?: GroupingMockScenario) {
    switch (scenario) {
      case 'temporary-session':
        this._previewOk = false;
        this._confirmError = 'TEMPORARY_SESSION';
        this._fingerprint = '';
        break;
      case 'stale-preview':
        this._previewOk = true;
        this._confirmError = 'STALE_PREVIEW';
        this._fingerprint = 'stale-fingerprint-0000000000000000000000000000000000000000000000000000000000000000';
        break;
      case 'story-already-used':
        this._previewOk = true;
        this._confirmError = 'STORY_ALREADY_USED';
        this._fingerprint = 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6a7b8c9d0e1f2a3b4c5d6a7b8c9d0';
        break;
      case 'network-error':
        this._previewOk = false;
        this._confirmError = 'NETWORK_ERROR';
        this._fingerprint = '';
        break;
      default: // normal-2-stories, single-story, undefined
        this._previewOk = true;
        this._confirmError = null;
        this._fingerprint = 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6a7b8c9d0e1f2a3b4c5d6a7b8c9d0';
        break;
    }
  }

  async previewWorkOrderGrouping(
    _sessionId: string,
    storyIds: string[],
  ): Promise<WorkOrderGroupingPreview> {
    await delay();
    if (!this._previewOk) {
      if (this._confirmError === 'TEMPORARY_SESSION') {
        throw new GroupingApiError('TEMPORARY_SESSION', '临时会话不支持此操作');
      }
      throw new GroupingApiError('NETWORK_ERROR', '模拟网络错误');
    }
    return mockPreviewNormal(storyIds);
  }

  async confirmWorkOrderGrouping(
    _sessionId: string,
    request: WorkOrderGroupingConfirmRequest,
  ): Promise<WorkOrderGroupingConfirm> {
    await delay();
    if (this._confirmError) {
      throw new GroupingApiError(this._confirmError, `模拟错误: ${this._confirmError}`);
    }
    return mockConfirmNormal(request.requestId, request.groups);
  }

  async fetchWorkOrderStorySnapshots(
    workOrderId: string,
  ): Promise<WorkOrderStorySnapshot[]> {
    await delay();
    return mockSnapshots(workOrderId);
  }
}

// ── Factory ──

import { getApiMode } from '@/features/ai-assistant/api/http-client';

let _apiInstance: WorkOrderGroupingApi | null = null;

export function getWorkOrderGroupingApi(): WorkOrderGroupingApi {
  if (!_apiInstance) {
    if (getApiMode() === 'http') {
      _apiInstance = new HttpWorkOrderGroupingApi();
    } else {
      _apiInstance = new MockWorkOrderGroupingApi();
    }
  }
  return _apiInstance;
}

/** 仅测试用：重置 API 实例 */
export function resetWorkOrderGroupingApi(): void {
  _apiInstance = null;
}

/** 仅测试用：以指定场景创建 Mock API */
export function createMockGroupingApi(scenario?: GroupingMockScenario): WorkOrderGroupingApi {
  return new MockWorkOrderGroupingApi(scenario);
}
