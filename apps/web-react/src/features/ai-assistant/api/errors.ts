import type { SemanticErrorCode } from '../schemas';

export class AssistantApiError extends Error {
  constructor(
    public readonly code: SemanticErrorCode,
    message: string,
    public readonly currentRowVersion?: number,
  ) {
    super(message);
    this.name = 'AssistantApiError';
  }
}

const ERROR_MESSAGES: Record<SemanticErrorCode, string> = {
  SESSION_NOT_FOUND: '会话不存在或已删除',
  SESSION_ARCHIVED: '会话已归档，只读',
  SESSION_PROJECT_MISMATCH: '会话不属于当前项目',
  TEMPORARY_SESSION_CONTEXT_FORBIDDEN: '临时会话不支持选择项目资料',
  CONTEXT_RESOURCE_NOT_FOUND: '所选资料不存在',
  CONTEXT_RESOURCE_PROJECT_MISMATCH: '所选资料不属于当前项目',
  CONTEXT_ALREADY_SELECTED: '该资料已在上下文中',
  BRAINSTORM_RUN_ALREADY_ACTIVE: '已有正在进行的分析',
  STRUCTURED_OUTPUT_INVALID: '结构化输出校验失败',
  CONCLUSION_NOT_FOUND: '结论条目不存在',
  CONCLUSION_ROW_VERSION_CONFLICT: '数据已被其他操作修改，已刷新',
  REVISION_ALREADY_RESOLVED: '该修订建议已被处理',
  PROJECT_ACCESS_DENIED: '无权访问该项目',
};

export function getErrorMessage(code: SemanticErrorCode): string {
  return ERROR_MESSAGES[code];
}
