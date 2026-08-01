/** UserStoryRefinementApi HTTP Adapter — Phase 10B1-F4 */

import { v4 as uuidv4 } from 'uuid';
import { ApiError, ConnectionError, UnexpectedResponse, apiClient } from '@/api/client';
import type { UserStoryRefinementApi, StoryRefineInput, StoryRefinementResultView } from './refinement-interface';
import type { UserStoryVersionView, StoryErrorCode } from '../story-schemas';
import { mapKeysToCamel } from './dto-mapper';
import { StoryApiError } from './story-errors';

// ── Error mapping ──

function mapRefinementHttpError(status: number, detail?: string): StoryErrorCode {
  const d = (detail ?? '').toLowerCase();
  if (status === 404) {
    if (d.includes('session')) return 'SESSION_NOT_FOUND';
    if (d.includes('story')) return 'STORY_NOT_FOUND';
    if (d.includes('version')) return 'VERSION_NOT_FOUND';
    return 'STORY_NOT_FOUND';
  }
  if (status === 409) {
    if (d.includes('discarded')) return 'STORY_DISCARDED';
    return 'STORY_DISCARDED';
  }
  if (status === 422) {
    if (d.includes('base_version') || d.includes('失效')) return 'BASE_VERSION_INVALID';
    if (d.includes('output') || d.includes('invalid')) return 'REFINEMENT_OUTPUT_INVALID';
    return 'REFINEMENT_OUTPUT_INVALID';
  }
  if (status === 500) {
    return 'REFINEMENT_FAILED';
  }
  return 'REFINEMENT_FAILED';
}

function handleRefinementError(e: unknown): never {
  if (e instanceof StoryApiError) throw e;
  if (e instanceof ConnectionError) {
    throw new StoryApiError('NETWORK_ERROR', '网络连接异常，请检查连接后重试');
  }
  if (e instanceof UnexpectedResponse) {
    throw new StoryApiError('REFINEMENT_FAILED', '服务返回异常响应');
  }
  if (e instanceof ApiError) {
    const code = mapRefinementHttpError(e.httpStatus, e.detail);
    throw new StoryApiError(code, e.detail ?? `HTTP ${e.httpStatus}`);
  }
  throw e;
}

// ── Version mapper (shared with story-http pattern) ──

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
    changeSource: String(v.changeSource ?? 'ai_refinement') as UserStoryVersionView['changeSource'],
    changeReason: v.changeReason ? String(v.changeReason) : null,
    sourceBatchId: v.sourceBatchId ? String(v.sourceBatchId) : null,
    isAdopted: v.isAdopted === true,
    createdAt: String(v.createdAt ?? new Date().toISOString()),
  };
}

// ── Result mapper ──

function mapRefinementResult(raw: Record<string, unknown>): StoryRefinementResultView {
  const r = mapKeysToCamel<Record<string, unknown>>(raw);

  // new_version must be non-null for rewrite
  const newVersionRaw = r.newVersion as Record<string, unknown> | null | undefined;
  if (!newVersionRaw || !newVersionRaw.id) {
    throw new UnexpectedResponse('refine endpoint 返回的 new_version 为空');
  }

  return {
    skillRunId: String(r.skillRunId ?? uuidv4()),
    operation: String(r.operation ?? 'rewrite'),
    newVersion: mapVersion(newVersionRaw),
    newStories: Array.isArray(r.newStories) ? r.newStories : [],
    changeSummary: String(r.changeSummary ?? ''),
    warnings: Array.isArray(r.warnings) ? r.warnings.map(String) : [],
  };
}

// ── Implementation ──

export class HttpUserStoryRefinementApi implements UserStoryRefinementApi {
  private basePath = '/brainstorm';
  private _sessionIdGetter: (() => string) | null = null;

  setSessionIdGetter(getter: () => string): void {
    this._sessionIdGetter = getter;
  }

  private activeSessionId(): string {
    if (!this._sessionIdGetter) {
      throw new StoryApiError(
        'SESSION_NOT_FOUND',
        'Session getter 未注入',
      );
    }
    return this._sessionIdGetter();
  }

  async refineStory(
    storyId: string,
    data: StoryRefineInput,
  ): Promise<StoryRefinementResultView> {
    const sessionId = this.activeSessionId();
    const path = `${this.basePath}/sessions/${sessionId}/stories/${storyId}/refine`;

    const body: Record<string, unknown> = {
      operation: data.operation,
      request_id: data.requestId,
      generation_intent_id: data.generationIntentId,
      user_instruction: data.userInstruction,
      related_story_ids: data.relatedStoryIds,
      base_version_id: data.baseVersionId,
    };

    try {
      const raw = await apiClient.post<unknown>(path, body);
      return mapRefinementResult(raw as Record<string, unknown>);
    } catch (e) {
      handleRefinementError(e);
    }
  }
}
