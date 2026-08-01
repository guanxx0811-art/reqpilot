import type { StoryErrorCode } from '../story-schemas';

export class StoryApiError extends Error {
  constructor(
    public readonly code: StoryErrorCode,
    message: string,
    public readonly currentRowVersion?: number,
  ) {
    super(message);
    this.name = 'StoryApiError';
  }
}

const ERROR_MESSAGES: Record<StoryErrorCode, string> = {
  SESSION_NOT_FOUND: '会话不存在',
  SESSION_NOT_READY: '会话尚未准备好生成',
  SESSION_INSUFFICIENT: '信息不足，无法生成 User Stories',
  GENERATION_ALREADY_ACTIVE: '已有正在进行的生成任务',
  STORY_NOT_FOUND: 'Story 不存在',
  STORY_DISCARDED: 'Story 已废弃，只读',
  STORY_ROW_VERSION_CONFLICT: '数据已被其他操作修改，已刷新',
  VERSION_NOT_FOUND: '版本不存在',
  VERSION_WRONG_STORY: '版本不属于此 Story',
  ALREADY_ADOPTED: '已是当前采用版本',
  ADOPTED_VERSION_REQUIRED: '请先采用一个版本',
  PROJECT_ACCESS_DENIED: '无权访问该项目',
  TEMPORARY_SESSION: '临时会话不支持此操作',
  REFINEMENT_OUTPUT_INVALID: 'AI 输出不符合预期，请更换描述后重试',
  BASE_VERSION_INVALID: '基础版本已失效，请关闭后重新打开',
  REFINEMENT_FAILED: '服务异常，请稍后重试',
  NETWORK_ERROR: '网络连接异常，请检查连接后重试',
};

export function getStoryErrorMessage(code: StoryErrorCode): string {
  return ERROR_MESSAGES[code];
}
