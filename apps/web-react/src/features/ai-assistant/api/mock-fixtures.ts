import type { AssistantSessionView, AssistantMessageView, ConclusionItemView, ConclusionRevisionView, ContextSelectionView } from '../schemas';

// ── Fixed UUIDs ──

const UUID = {
  SESSION_1: '10000000-0000-4000-a000-000000000001',
  SESSION_2: '10000000-0000-4000-a000-000000000002',
  SESSION_3: '10000000-0000-4000-a000-000000000003',
  PROJECT_1: '20000000-0000-4000-a000-000000000001',
  MSG_USER_1: '30000000-0000-4000-a000-000000000001',
  MSG_ASSISTANT_1: '30000000-0000-4000-a000-000000000002',
  MSG_USER_2: '30000000-0000-4000-a000-000000000003',
  MSG_ASSISTANT_2: '30000000-0000-4000-a000-000000000004',
  MSG_USER_3: '30000000-0000-4000-a000-000000000005',
  MSG_ASSISTANT_3: '30000000-0000-4000-a000-000000000006',
  MSG_ASSISTANT_FAILED: '30000000-0000-4000-a000-000000000007',
  TURN_1: '40000000-0000-4000-a000-000000000001',
  TURN_2: '40000000-0000-4000-a000-000000000002',
  TURN_3: '40000000-0000-4000-a000-000000000003',
  CONCLUSION_1: '50000000-0000-4000-a000-000000000001',
  CONCLUSION_2: '50000000-0000-4000-a000-000000000002',
  CONCLUSION_3: '50000000-0000-4000-a000-000000000003',
  CONCLUSION_4: '50000000-0000-4000-a000-000000000004',
  CONCLUSION_5: '50000000-0000-4000-a000-000000000005',
  REVISION_1: '60000000-0000-4000-a000-000000000001',
  REVISION_2: '60000000-0000-4000-a000-000000000002',
  CONTEXT_1: '70000000-0000-4000-a000-000000000001',
  CONTEXT_2: '70000000-0000-4000-a000-000000000002',
  CONTEXT_3: '70000000-0000-4000-a000-000000000003',
  DOC_1: '80000000-0000-4000-a000-000000000001',
  DOC_2: '80000000-0000-4000-a000-000000000002',
  REQ_VERSION_1: '90000000-0000-4000-a000-000000000001',
} as const;

// ── Fixed Timestamps ──

const TS = {
  BASE: '2026-07-31T10:00:00Z',
  T1: '2026-07-31T10:05:00Z',
  T2: '2026-07-31T10:10:00Z',
  T3: '2026-07-31T10:15:00Z',
  T4: '2026-07-31T10:20:00Z',
  T5: '2026-07-31T10:25:00Z',
  T6: '2026-07-31T10:30:00Z',
} as const;

// ── Fixture data builders ──

function makeSession(
  id: string,
  overrides: Partial<AssistantSessionView> = {},
): AssistantSessionView {
  return {
    id,
    title: '未命名会话',
    mode: 'temporary',
    projectId: null,
    projectName: null,
    status: 'active',
    messageCount: 0,
    createdAt: TS.BASE,
    updatedAt: TS.BASE,
    ...overrides,
  };
}

function makeMessage(
  id: string,
  sessionId: string,
  overrides: Partial<AssistantMessageView> = {},
): AssistantMessageView {
  return {
    id,
    sessionId,
    role: 'user',
    content: '',
    status: 'complete',
    structuredExtractionStatus: null,
    turnContextNote: null,
    createdAt: TS.BASE,
    ...overrides,
  };
}

function makeConclusion(
  id: string,
  sessionId: string,
  overrides: Partial<ConclusionItemView> = {},
): ConclusionItemView {
  return {
    id,
    sessionId,
    category: 'business_rule',
    content: '',
    status: 'ai_suggested',
    rowVersion: 1,
    proposedChange: null,
    sourceRefs: [],
    createdAt: TS.BASE,
    updatedAt: TS.BASE,
    ...overrides,
  };
}

function makeContextSelection(
  id: string,
  sessionId: string,
  overrides: Partial<ContextSelectionView> = {},
): ContextSelectionView {
  return {
    id,
    sessionId,
    contextType: 'document_version',
    resourceId: UUID.DOC_1,
    resourceLabel: '项目文档',
    isDefault: false,
    isTempAdded: false,
    isTempExcluded: false,
    available: true,
    ...overrides,
  };
}

function makeRevision(
  id: string,
  conclusionItemId: string,
  overrides: Partial<ConclusionRevisionView> = {},
): ConclusionRevisionView {
  return {
    id,
    conclusionItemId,
    previousContent: '旧内容',
    previousStatus: 'ai_suggested',
    newContent: '新内容',
    newStatus: 'confirmed',
    source: 'ai_proposal',
    createdAt: TS.T3,
    ...overrides,
  };
}

// ── Internal state interface for fixture loading ──

export interface MockAdapterState {
  sessions: Map<string, AssistantSessionView>;
  messages: Map<string, AssistantMessageView[]>;
  conclusions: Map<string, ConclusionItemView[]>;
  contextSelections: Map<string, ContextSelectionView[]>;
  revisions: Map<string, ConclusionRevisionView[]>;
}

function seedSession(state: MockAdapterState, s: AssistantSessionView) {
  state.sessions.set(s.id, s);
  if (!state.messages.has(s.id)) state.messages.set(s.id, []);
  if (!state.conclusions.has(s.id)) state.conclusions.set(s.id, []);
  if (!state.contextSelections.has(s.id)) state.contextSelections.set(s.id, []);
}

function addMessages(state: MockAdapterState, sessionId: string, msgs: AssistantMessageView[]) {
  const existing = state.messages.get(sessionId) ?? [];
  state.messages.set(sessionId, [...existing, ...msgs]);
}

function addConclusions(state: MockAdapterState, sessionId: string, items: ConclusionItemView[]) {
  const existing = state.conclusions.get(sessionId) ?? [];
  state.conclusions.set(sessionId, [...existing, ...items]);
}

function addContextSelections(state: MockAdapterState, sessionId: string, items: ContextSelectionView[]) {
  const existing = state.contextSelections.get(sessionId) ?? [];
  state.contextSelections.set(sessionId, [...existing, ...items]);
}

function addRevisions(state: MockAdapterState, itemId: string, revs: ConclusionRevisionView[]) {
  const existing = state.revisions.get(itemId) ?? [];
  state.revisions.set(itemId, [...existing, ...revs]);
}

// ── Scenario loaders ──

function loadEmpty(_state: MockAdapterState) {
  void _state;
  // no sessions — empty
}

function loadProjectSession(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: '支付需求分析',
    mode: 'project',
    projectId: UUID.PROJECT_1,
    projectName: '支付系统升级',
    status: 'active',
    messageCount: 2,
    updatedAt: TS.T1,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user',
      content: '请分析支付相关的需求',
      createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_1, s.id, {
      role: 'assistant',
      content: '好的，我来分析支付需求。从材料中我提取到以下关键点：\n\n1. 需要支持微信和支付宝支付\n2. 退款流程需要人工审核\n3. 支付超时时间设为 30 分钟',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T1,
    }),
  ]);
  addContextSelections(state, s.id, [
    makeContextSelection(UUID.CONTEXT_1, s.id, {
      contextType: 'document_version',
      resourceId: UUID.DOC_1,
      resourceLabel: '支付系统需求文档 v2.3',
      isDefault: true,
      isTempAdded: false,
      isTempExcluded: false,
      available: true,
    }),
  ]);
}

function loadMultiTurn(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: '多轮对话分析',
    mode: 'project',
    projectId: UUID.PROJECT_1,
    projectName: '用户中心',
    status: 'active',
    messageCount: 6,
    updatedAt: TS.T5,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user',
      content: '分析用户注册的需求',
      createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_1, s.id, {
      role: 'assistant',
      content: '从材料中分析，用户注册涉及以下需求…',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T1,
    }),
    makeMessage(UUID.MSG_USER_2, s.id, {
      role: 'user',
      content: '加上手机验证的需求',
      createdAt: TS.T2,
    }),
    makeMessage(UUID.MSG_ASSISTANT_2, s.id, {
      role: 'assistant',
      content: '好的，在手机验证方面…',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T3,
    }),
    makeMessage(UUID.MSG_USER_3, s.id, {
      role: 'user',
      content: '还需要考虑邮箱验证',
      createdAt: TS.T4,
    }),
    makeMessage(UUID.MSG_ASSISTANT_3, s.id, {
      role: 'assistant',
      content: '综合手机和邮箱验证…',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T5,
    }),
  ]);
}

function loadMixedConclusions(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: '需求分析结论',
    mode: 'project',
    projectId: UUID.PROJECT_1,
    projectName: '订单系统',
    status: 'active',
    messageCount: 2,
    updatedAt: TS.T2,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user', content: '分析订单系统的需求', createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_1, s.id, {
      role: 'assistant',
      content: '已分析订单系统需求，请查看结构化结论。',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T1,
    }),
  ]);
  addConclusions(state, s.id, [
    makeConclusion(UUID.CONCLUSION_1, s.id, {
      category: 'user_role',
      content: '订单管理员可以查看和管理所有订单',
      status: 'confirmed',
      rowVersion: 1,
      sourceRefs: [
        { type: 'project_document', reference: '订单系统需求文档 §3.1', label: '订单系统需求文档 §3.1', available: true },
      ],
      updatedAt: TS.T1,
    }),
    makeConclusion(UUID.CONCLUSION_2, s.id, {
      category: 'business_rule',
      content: '订单超时 30 分钟后自动取消',
      status: 'ai_suggested',
      rowVersion: 1,
      sourceRefs: [
        { type: 'ai_inference', reference: 'ai-infer-001', label: 'AI 从对话推断', available: true },
      ],
      updatedAt: TS.T1,
    }),
    makeConclusion(UUID.CONCLUSION_3, s.id, {
      category: 'clarification_question',
      content: '退款是否支持原路退回和余额退回两种方式？',
      status: 'needs_clarification',
      rowVersion: 1,
      sourceRefs: [
        { type: 'project_document', reference: '退款流程 §2.1', label: '退款流程 §2.1', available: true },
      ],
      updatedAt: TS.T1,
    }),
  ]);
}

function loadProposedChange(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: 'AI 修改建议',
    mode: 'project',
    projectId: UUID.PROJECT_1,
    projectName: '物流系统',
    status: 'active',
    messageCount: 2,
    updatedAt: TS.T2,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user', content: '再分析一下物流环节', createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_1, s.id, {
      role: 'assistant',
      content: '好的，根据最新讨论，我建议更新以下结论…',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T1,
    }),
  ]);
  addConclusions(state, s.id, [
    makeConclusion(UUID.CONCLUSION_1, s.id, {
      category: 'business_rule',
      content: '发货后 7 天内可申请退货',
      status: 'confirmed',
      rowVersion: 2,
      proposedChange: {
        id: UUID.REVISION_1,
        proposedContent: '发货后 14 天内可申请退货',
        proposedStatus: 'confirmed',
        reason: '根据最新行业标准，建议延长至 14 天',
      },
      sourceRefs: [
        { type: 'project_document', reference: '售后政策 §4.2', label: '售后政策 §4.2', available: true },
      ],
      updatedAt: TS.T2,
    }),
  ]);
  addRevisions(state, UUID.CONCLUSION_1, [
    makeRevision(UUID.REVISION_1, UUID.CONCLUSION_1, {
      previousContent: '发货后 7 天内可申请退货',
      previousStatus: 'confirmed',
      newContent: '发货后 14 天内可申请退货',
      newStatus: 'confirmed',
      source: 'ai_proposal',
      createdAt: TS.T2,
    }),
    makeRevision(UUID.REVISION_2, UUID.CONCLUSION_1, {
      previousContent: '发货后 5 天内可申请退货',
      previousStatus: 'ai_suggested',
      newContent: '发货后 7 天内可申请退货',
      newStatus: 'confirmed',
      source: 'user_confirm',
      createdAt: TS.T1,
    }),
  ]);
}

function loadUnavailableSource(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: '部分来源不可用',
    mode: 'project',
    projectId: UUID.PROJECT_1,
    projectName: '库存系统',
    status: 'active',
    messageCount: 2,
    updatedAt: TS.T1,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user', content: '分析库存管理需求', createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_1, s.id, {
      role: 'assistant',
      content: '部分参考文档已被删除…',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T1,
    }),
  ]);
  addConclusions(state, s.id, [
    makeConclusion(UUID.CONCLUSION_1, s.id, {
      category: 'business_rule',
      content: '库存低于安全库存时自动预警',
      status: 'ai_suggested',
      rowVersion: 1,
      sourceRefs: [
        { type: 'project_document', reference: '库存管理规范 §3.2', label: '库存管理规范 §3.2', available: false },
        { type: 'ai_inference', reference: 'ai-infer-002', label: 'AI 从上下文推断', available: true },
      ],
      updatedAt: TS.T1,
    }),
  ]);
  addContextSelections(state, s.id, [
    makeContextSelection(UUID.CONTEXT_1, s.id, {
      contextType: 'document_version',
      resourceId: UUID.DOC_1,
      resourceLabel: '库存管理规范 v1.0',
      isDefault: true,
      available: false,
    }),
  ]);
}

function loadStructuredFailed(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: '结论整理失败',
    mode: 'temporary',
    status: 'active',
    messageCount: 2,
    updatedAt: TS.T1,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user', content: '分析这个复杂需求', createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_FAILED, s.id, {
      role: 'assistant',
      content: '这是一段关于复杂业务流程的分析回复…',
      status: 'complete',
      structuredExtractionStatus: 'failed',
      createdAt: TS.T1,
    }),
  ]);
}

function loadArchivedSession(state: MockAdapterState) {
  const s = makeSession(UUID.SESSION_1, {
    title: '已完成的需求分析',
    mode: 'project',
    projectId: UUID.PROJECT_1,
    projectName: '网关系统',
    status: 'archived',
    messageCount: 2,
    updatedAt: TS.T1,
  });
  seedSession(state, s);
  addMessages(state, s.id, [
    makeMessage(UUID.MSG_USER_1, s.id, {
      role: 'user', content: '分析网关需求', createdAt: TS.BASE,
    }),
    makeMessage(UUID.MSG_ASSISTANT_1, s.id, {
      role: 'assistant',
      content: '网关需求分析完成…',
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      createdAt: TS.T1,
    }),
  ]);
  addConclusions(state, s.id, [
    makeConclusion(UUID.CONCLUSION_1, s.id, {
      category: 'business_rule',
      content: '网关限流策略：每秒 1000 请求',
      status: 'confirmed',
      rowVersion: 1,
      updatedAt: TS.T1,
    }),
  ]);
}

function loadConflict(state: MockAdapterState) {
  // Same as mixed-conclusions but with row version tracking for conflict tests
  loadMixedConclusions(state);
  // The mock adapter will use the conflict scenario name to throw on row version mismatch
}

function loadAccessDenied(_state: MockAdapterState) {
  void _state;
  // The mock adapter will throw PROJECT_ACCESS_DENIED when scenario is 'access-denied'
}

const SCENARIO_LOADERS: Record<string, (state: MockAdapterState) => void> = {
  'empty': loadEmpty,
  'project-session': loadProjectSession,
  'multi-turn': loadMultiTurn,
  'mixed-conclusions': loadMixedConclusions,
  'proposed-change': loadProposedChange,
  'unavailable-source': loadUnavailableSource,
  'structured-failed': loadStructuredFailed,
  'archived-session': loadArchivedSession,
  'conflict': loadConflict,
  'access-denied': loadAccessDenied,
};

export function loadFixture(state: MockAdapterState, scenario: string): void {
  const loader = SCENARIO_LOADERS[scenario];
  if (loader) {
    loader(state);
  }
}
