import type {
  GenerationReadinessView,
  GenerationBatchView,
  UserStorySummaryView,
  UserStoryDetailView,
  UserStoryVersionView,
  UserStoryFieldDiffView,
} from '../story-schemas';

export interface UserStoryAssistantApi {
  // ── Generation (3 methods) ──
  getGenerationReadiness(sessionId: string): Promise<GenerationReadinessView>;
  generateStories(
    sessionId: string,
    params?: { acknowledgePartial?: boolean },
  ): Promise<GenerationBatchView>;
  listGenerationBatches(sessionId: string): Promise<GenerationBatchView[]>;

  // ── Stories (4 methods) ──
  listStories(sessionId: string): Promise<UserStorySummaryView[]>;
  getStory(storyId: string): Promise<UserStoryDetailView>;
  confirmStory(
    storyId: string,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView>;
  discardStory(
    storyId: string,
    expectedRowVersion: number,
  ): Promise<void>;

  // ── Versions (3 methods) ──
  listStoryVersions(storyId: string): Promise<UserStoryVersionView[]>;
  getStoryVersion(
    storyId: string,
    versionId: string,
  ): Promise<UserStoryVersionView>;
  compareStoryVersions(
    storyId: string,
    leftVersionId: string,
    rightVersionId: string,
  ): Promise<UserStoryFieldDiffView[]>;

  // ── Adoption (1 method) ──
  adoptStoryVersion(
    storyId: string,
    versionId: string,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView>;

  // ── Edit (1 method) ──
  editStory(
    storyId: string,
    data: StoryEditInput,
    expectedRowVersion: number,
  ): Promise<UserStoryDetailView>;
}

export interface StoryEditInput {
  title: string;
  userRole?: string;
  goal?: string;
  businessValue?: string;
  description?: string;
  acceptanceCriteria?: string[];
  businessRules?: string[];
  assumptions?: string[];
  dependencies?: string[];
  risks?: string[];
  priority?: string;
  adoptAfterSave?: boolean;
}
