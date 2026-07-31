import type { GenerationReadinessView, GenerationBatchView, UserStorySummaryView, UserStoryDetailView, UserStoryVersionView } from './story-schemas';

export const STORY_LABELS = {
  readiness: {
    ready: '分析充分，可以生成 User Stories',
    partial: '部分内容待确认',
    insufficient: '信息不足，无法生成 User Stories',
  } as const,
  batchStatus: {
    pending: '生成中',
    running: '生成中',
    completed: '已完成',
    failed: '生成失败',
  } as const,
  storyStatus: {
    draft: '草稿',
    confirmed: '已确认',
    discarded: '已废弃',
  } as const,
  changeSource: {
    ai_generated: 'AI 生成',
    user_edit: '用户编辑',
    ai_refinement: 'AI 精炼',
    split: '拆分',
    merge: '合并',
  } as const,
  changeType: {
    added: '新增',
    removed: '删除',
    changed: '修改',
  } as const,
} as const;

// ── Mock fixture helpers ──

export interface StoryMockState {
  readiness: Map<string, GenerationReadinessView>;
  batches: Map<string, GenerationBatchView[]>;
  stories: Map<string, UserStorySummaryView[]>;
  storyDetails: Map<string, UserStoryDetailView>;
  versions: Map<string, UserStoryVersionView[]>;
  versionDetails: Map<string, UserStoryVersionView>;
  versionCounter: Map<string, number>;
}

export function createEmptyStoryState(): StoryMockState {
  return {
    readiness: new Map(),
    batches: new Map(),
    stories: new Map(),
    storyDetails: new Map(),
    versions: new Map(),
    versionDetails: new Map(),
    versionCounter: new Map(),
  };
}
