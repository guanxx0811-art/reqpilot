import type { UserStoryVersionView } from '../story-schemas';

/** User Story AI Refinement API —— Phase 10B1-F4 */
export interface UserStoryRefinementApi {
  refineStory(
    storyId: string,
    data: StoryRefineInput,
  ): Promise<StoryRefinementResultView>;
}

export interface StoryRefineInput {
  /** F4 固定为 "rewrite" */
  operation: string;
  /** 每调用生成新 UUID（仅追踪，当前 refine 路径未启用幂等） */
  requestId: string;
  /** 每调用生成新 UUID（Skill 输入必填，用于生成意图追踪） */
  generationIntentId: string;
  /** 用户自由文本，trim 后不能为空 */
  userInstruction: string;
  /** F4 传 [] */
  relatedStoryIds: string[];
  /** 本次优化基础版本 ID（Modal 打开时固定） */
  baseVersionId: string;
}

export interface StoryRefinementResultView {
  skillRunId: string;
  operation: string;
  /** 新创建的版本（后端最小契约补充后非空） */
  newVersion: UserStoryVersionView;
  /** split/merge 场景的新 Story 列表（F4 不使用） */
  newStories: unknown[];
  /** 模型输出的变更摘要 */
  changeSummary: string;
  /** 模型输出的警告 */
  warnings: string[];
}
