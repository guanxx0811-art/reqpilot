/**
 * Centralized Chinese label mappings for all backend enums.
 * API values remain snake_case; UI only displays Chinese.
 * Unknown values fall back to "未知…" prefix + raw value.
 */

// ── WorkOrder Status ──
const WO_STATUS_MAP: Record<string, string> = {
  draft: '草稿',
  ai_review_queued: 'AI 评审排队中',
  ai_review_running: 'AI 评审执行中',
  ai_review_pending_confirmation: 'AI 评审结果待确认',
  awaiting_human_review: '待人工审核',
  human_review_in_progress: '人工审核中',
  registration_in_progress: '正在记入需求登记表',
  registration_failed: '需求登记失败',
  completed: '已完成',
  cancelling: '正在取消',
  cancelled: '已取消',
};

// ── WorkOrder Phase ──
const WO_PHASE_MAP: Record<string, string> = {
  document_preparation: '文档准备',
  ai_review: 'AI 需求评审',
  human_review: '人工审核',
  requirement_registration: '记入需求登记表',
};

// ── Requirement Type ──
const REQ_TYPE_MAP: Record<string, string> = {
  functional: '功能需求',
  non_functional: '非功能需求',
  permission: '权限需求',
  integration: '集成需求',
  data: '数据需求',
  business_rule: '业务规则',
  clarification: '待澄清项',
};

// ── Risk Level ──
const RISK_MAP: Record<string, string> = {
  low: '低风险',
  medium: '中风险',
  high: '高风险',
  critical: '严重风险',
};

// ── Review Decision ──
const DECISION_MAP: Record<string, string> = {
  confirmed: '确认',
  confirmed_after_edit: '修改后确认',
  clarification_required: '待澄清',
  rejected: '驳回',
};

// ── Registry Action ──
const REGISTRY_ACTION_MAP: Record<string, string> = {
  create_new: '新增正式需求',
  update_existing: '更新已有需求',
  no_longer_applicable: '本版本不再适用',
};

// ── Requirement Status ──
const REQ_STATUS_MAP: Record<string, string> = {
  draft: '草稿',
  needs_clarification: '待澄清',
  confirmed: '已确认',
  rejected: '已拒绝',
  superseded: '已取代',
  implemented: '已实现',
};

function safeLabel(map: Record<string, string>, key: string, fallbackPrefix: string): string {
  return map[key] ?? `${fallbackPrefix}（${key}）`;
}

export const label = {
  workOrderStatus: (key: string) => safeLabel(WO_STATUS_MAP, key, '未知状态'),
  workOrderPhase: (key: string) => safeLabel(WO_PHASE_MAP, key, '未知阶段'),
  requirementType: (key: string) => safeLabel(REQ_TYPE_MAP, key, '未知类型'),
  requirementStatus: (key: string) => safeLabel(REQ_STATUS_MAP, key, '未知状态'),
  risk: (key: string) => safeLabel(RISK_MAP, key, '未知风险'),
  reviewDecision: (key: string) => safeLabel(DECISION_MAP, key, '未知决定'),
  registryAction: (key: string) => safeLabel(REGISTRY_ACTION_MAP, key, '未知操作'),
};

// Re-export maps for direct use when needed
export const LABELS = {
  WO_STATUS: WO_STATUS_MAP,
  WO_PHASE: WO_PHASE_MAP,
  REQ_TYPE: REQ_TYPE_MAP,
  RISK: RISK_MAP,
  DECISION: DECISION_MAP,
  REGISTRY_ACTION: REGISTRY_ACTION_MAP,
} as const;
