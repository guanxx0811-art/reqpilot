/** 导出资格判断 — 独立模块，不混入组件文件 */

import type { UserStorySummaryView } from '../story-schemas';

/** 判断 Story 是否可导出（不废弃 + 有 adopted version） */
export function isStoryExportable(story: UserStorySummaryView | undefined): {
  exportable: boolean;
  reason?: string;
} {
  if (!story) return { exportable: false, reason: '未选中 Story' };
  if (story.status === 'discarded') return { exportable: false, reason: '当前 Story 已废弃，无法导出' };
  if (story.adoptedVersionNumber === null) return { exportable: false, reason: '当前 Story 尚未采用版本，请先采用一个版本' };
  return { exportable: true };
}

/** 判断列表中是否有可导出的 Story */
export function hasAdoptedStories(stories: UserStorySummaryView[]): boolean {
  return stories.some((s) => s.status !== 'discarded' && s.adoptedVersionNumber !== null);
}
