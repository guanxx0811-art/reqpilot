/** UserStoryRefinementApi Mock Adapter — Phase 10B1-F4 */

import type { UserStoryRefinementApi, StoryRefineInput, StoryRefinementResultView } from './refinement-interface';
import type { UserStoryVersionView } from '../story-schemas';
import type { StoryMockState } from '../story-labels';
import { StoryApiError } from './story-errors';

const MOCK_DELAY_MS = 150;

function delay(): Promise<void> {
  return new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
}

function nowISO(): string {
  return new Date().toISOString();
}

let _counter = 0;
function nextId(): string {
  _counter += 1;
  return `00000000-0000-4000-a000-${String(_counter).padStart(12, '0')}`;
}

export type RefinementMockScenario =
  | 'success'
  | 'discarded'
  | 'validation-error'
  | 'network-error';

export function createMockUserStoryRefinementApi(
  state: StoryMockState,
  scenario: RefinementMockScenario = 'success',
): UserStoryRefinementApi {
  return new MockUserStoryRefinementApiImpl(state, scenario);
}

class MockUserStoryRefinementApiImpl implements UserStoryRefinementApi {
  private state: StoryMockState;
  private scenario: RefinementMockScenario;

  constructor(state: StoryMockState, scenario: RefinementMockScenario) {
    this.state = state;
    this.scenario = scenario;
  }

  async refineStory(
    storyId: string,
    data: StoryRefineInput,
  ): Promise<StoryRefinementResultView> {
    await delay();

    // Check story exists and status
    const detail = this.state.storyDetails.get(storyId);
    if (!detail) {
      throw new StoryApiError('STORY_NOT_FOUND', 'Story 不存在');
    }

    if (this.scenario === 'discarded' || detail.status === 'discarded') {
      throw new StoryApiError('STORY_DISCARDED', 'Story 已废弃，不支持优化');
    }

    if (this.scenario === 'network-error') {
      throw new StoryApiError('NETWORK_ERROR', '网络连接异常，请检查连接后重试');
    }

    if (this.scenario === 'validation-error') {
      throw new StoryApiError('REFINEMENT_OUTPUT_INVALID', 'AI 输出不符合预期，请更换描述后重试');
    }

    // Verify base version exists
    const baseVersion = this.state.versionDetails.get(data.baseVersionId);
    if (!baseVersion || baseVersion.storyId !== storyId) {
      throw new StoryApiError('BASE_VERSION_INVALID', '基础版本已失效');
    }

    // Create new version
    const existingVersions = this.state.versions.get(storyId) ?? [];
    const newVersionNumber = existingVersions.length + 1;
    const newVersionId = nextId();

    // Use base version as template, modify title/description
    const newVersion: UserStoryVersionView = {
      id: newVersionId,
      storyId,
      versionNumber: newVersionNumber,
      title: baseVersion.title ? `【AI 优化】${baseVersion.title}` : 'AI 优化版本',
      userRole: baseVersion.userRole,
      goal: baseVersion.goal,
      businessValue: baseVersion.businessValue,
      description: baseVersion.description
        ? `${baseVersion.description}\n\n---\nAI 优化调整：${data.userInstruction}`
        : `AI 优化调整：${data.userInstruction}`,
      acceptanceCriteria: [...baseVersion.acceptanceCriteria],
      businessRules: [...baseVersion.businessRules],
      assumptions: [...baseVersion.assumptions],
      dependencies: [...baseVersion.dependencies],
      risks: [...baseVersion.risks],
      priority: baseVersion.priority,
      changeSource: 'ai_refinement',
      changeReason: data.userInstruction,
      sourceBatchId: null,
      isAdopted: false,
      createdAt: nowISO(),
    };

    // Update shared state
    this.state.versions.set(storyId, [...existingVersions, newVersion]);
    this.state.versionDetails.set(newVersionId, newVersion);

    return {
      skillRunId: nextId(),
      operation: 'rewrite',
      newVersion,
      newStories: [],
      changeSummary: `根据「${data.userInstruction}」优化了 Story 内容`,
      warnings: [],
    };
  }
}
