import type { ConclusionCategory, ConclusionItemStatus } from './schemas';

export const CATEGORY_LABELS: Record<ConclusionCategory, string> = {
  user_role: '用户角色',
  user_goal: '用户目标',
  business_value: '业务价值',
  scenario: '使用场景',
  in_scope: '范围内',
  out_of_scope: '范围外',
  business_rule: '业务规则',
  exception_path: '异常路径',
  constraint: '约束',
  dependency: '依赖',
  risk: '风险',
  assumption: '假设',
  clarification_question: '待澄清问题',
  discussion_conclusion: '讨论结论',
  story_readiness: 'User Story 生成准备度',
};

export const STATUS_LABELS: Record<ConclusionItemStatus, string> = {
  confirmed: '已确认',
  ai_suggested: 'AI 建议',
  needs_clarification: '待澄清',
};

export const SESSION_MODE_LABELS = {
  temporary: '临时探索',
  project: '项目会话',
} as const;

export const SESSION_STATUS_LABELS = {
  active: '进行中',
  archived: '已归档',
} as const;
