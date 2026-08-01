/** User Story 导出 API — 独立于 UserStoryAssistantApi */

export type ExportFormat = 'markdown' | 'txt' | 'xlsx';

export type ExportScope = 'selected' | 'all_adopted';

export interface ExportStoriesRequest {
  sessionId: string;
  format: ExportFormat;
  scope: ExportScope;
  /** scope=selected 时传入当前 story_id；all_adopted 时不传 */
  storyIds?: string[];
}

export interface ExportStoriesResult {
  blob: Blob;
  filename: string;
  mediaType: string;
}

export interface UserStoryExportApi {
  exportStories(
    req: ExportStoriesRequest,
    signal?: AbortSignal,
  ): Promise<ExportStoriesResult>;
}
