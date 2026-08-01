/** 活跃 Story session ID — 供 HTTP adapter 在接口方法缺少 sessionId 时使用 */

import { StoryApiError } from './story-errors';

let _activeSessionId: string | null = null;

/** 由 AssistantPage 在选中 session 变更时调用 */
export function setActiveStorySessionId(sessionId: string | null): void {
  _activeSessionId = sessionId;
}

/** HTTP adapter 内部使用；Mock adapter 不使用 */
export function getActiveStorySessionId(): string {
  if (!_activeSessionId) {
    throw new StoryApiError(
      'SESSION_NOT_FOUND',
      '没有活跃会话，请先选择或创建一个需求会话',
    );
  }
  return _activeSessionId;
}
