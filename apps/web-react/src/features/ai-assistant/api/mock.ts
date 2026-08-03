import type { BrainstormAssistantApi } from './interface';
import type {
  AssistantSessionView,
  AssistantMessageView,
  ConclusionItemView,
  ConclusionRevisionView,
  ContextSelectionView,
  BrainstormTurnView,
} from '../schemas';
import { AssistantApiError } from './errors';
import { loadFixture, type MockAdapterState } from './mock-fixtures';

const MOCK_DELAY_MS = 150;

function delay(): Promise<void> {
  return new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
}

// ── Fixed UUIDs for runtime-generated objects ──

let _counter = 0;
function nextId(): string {
  _counter += 1;
  return `00000000-0000-4000-a000-${String(_counter).padStart(12, '0')}`;
}

function nowISO(): string {
  return '2026-07-31T11:00:00Z';
}

// ── Scenario type（不属于 BrainstormAssistantApi） ──

export type BrainstormScenario =
  | 'empty'
  | 'project-session'
  | 'multi-turn'
  | 'mixed-conclusions'
  | 'proposed-change'
  | 'unavailable-source'
  | 'structured-failed'
  | 'archived-session'
  | 'conflict'
  | 'access-denied';

// ── Factory ──

export function createMockBrainstormAssistantApi(
  scenario?: BrainstormScenario,
): BrainstormAssistantApi {
  return new MockBrainstormAssistantApiImpl(scenario);
}

// ── Internal implementation ──

class MockBrainstormAssistantApiImpl implements BrainstormAssistantApi {
  private sessions: Map<string, AssistantSessionView> = new Map();
  private messages: Map<string, AssistantMessageView[]> = new Map();
  private conclusions: Map<string, ConclusionItemView[]> = new Map();
  private contextSelections: Map<string, ContextSelectionView[]> = new Map();
  private revisions: Map<string, ConclusionRevisionView[]> = new Map();
  private activeTurns: Map<string, string> = new Map(); // sessionId → turnId
  private scenario: string | undefined;
  private tempCounter = 0;

  constructor(scenario?: BrainstormScenario) {
    this.scenario = scenario;
    if (scenario) {
      const state: MockAdapterState = {
        sessions: this.sessions,
        messages: this.messages,
        conclusions: this.conclusions,
        contextSelections: this.contextSelections,
        revisions: this.revisions,
      };
      loadFixture(state, scenario);
    }
  }

  private requireSession(sessionId: string): AssistantSessionView {
    const s = this.sessions.get(sessionId);
    if (!s) throw new AssistantApiError('SESSION_NOT_FOUND', '会话不存在或已删除');
    return s;
  }

  // ── Sessions ──

  async listSessions(params: {
    projectId?: string;
    search?: string;
  }): Promise<AssistantSessionView[]> {
    await delay();
    let result = Array.from(this.sessions.values());
    if (params.projectId) {
      result = result.filter((s) => s.projectId === params.projectId);
    }
    if (params.search) {
      const q = params.search.toLowerCase();
      result = result.filter((s) => s.title.toLowerCase().includes(q));
    }
    result.sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
    return result;
  }

  async createTemporarySession(projectId?: string): Promise<AssistantSessionView> {
    await delay();
    this.tempCounter += 1;
    const id = nextId();
    const isProject = Boolean(projectId);
    const session: AssistantSessionView = {
      id,
      title: isProject ? `项目会话 ${this.tempCounter}` : `临时探索 ${this.tempCounter}`,
      mode: isProject ? 'project' : 'temporary',
      projectId: projectId ?? null,
      projectName: null,
      status: 'active',
      messageCount: 0,
      createdAt: nowISO(),
      updatedAt: nowISO(),
    };
    this.sessions.set(id, session);
    this.messages.set(id, []);
    this.conclusions.set(id, []);
    this.contextSelections.set(id, []);
    return session;
  }

  async getSession(sessionId: string): Promise<AssistantSessionView> {
    await delay();
    if (this.scenario === 'access-denied') {
      throw new AssistantApiError('PROJECT_ACCESS_DENIED', '无权访问该项目');
    }
    return this.requireSession(sessionId);
  }

  async renameSession(sessionId: string, title: string): Promise<AssistantSessionView> {
    await delay();
    const s = this.requireSession(sessionId);
    const updated: AssistantSessionView = { ...s, title, updatedAt: nowISO() };
    this.sessions.set(sessionId, updated);
    return updated;
  }

  async archiveSession(sessionId: string): Promise<AssistantSessionView> {
    await delay();
    const s = this.requireSession(sessionId);
    const updated: AssistantSessionView = { ...s, status: 'archived', updatedAt: nowISO() };
    this.sessions.set(sessionId, updated);
    return updated;
  }

  async restoreSession(sessionId: string): Promise<AssistantSessionView> {
    await delay();
    const s = this.requireSession(sessionId);
    const updated: AssistantSessionView = { ...s, status: 'active', updatedAt: nowISO() };
    this.sessions.set(sessionId, updated);
    return updated;
  }

  async deleteSession(sessionId: string): Promise<void> {
    await delay();
    this.requireSession(sessionId);
    this.sessions.delete(sessionId);
    this.messages.delete(sessionId);
    this.conclusions.delete(sessionId);
    this.contextSelections.delete(sessionId);
  }

  // ── Messages / Turns ──

  async listMessages(sessionId: string): Promise<AssistantMessageView[]> {
    await delay();
    this.requireSession(sessionId);
    return this.messages.get(sessionId) ?? [];
  }

  async sendTurn(sessionId: string, content: string): Promise<BrainstormTurnView> {
    await delay();
    const s = this.requireSession(sessionId);
    if (s.status === 'archived') {
      throw new AssistantApiError('SESSION_ARCHIVED', '会话已归档，只读');
    }

    const userMsgId = nextId();
    const assistantMsgId = nextId();
    const turnId = nextId();

    const userMsg: AssistantMessageView = {
      id: userMsgId,
      sessionId,
      role: 'user',
      content,
      status: 'complete',
      structuredExtractionStatus: null,
      turnContextNote: null,
      createdAt: nowISO(),
    };

    const assistantMsg: AssistantMessageView = {
      id: assistantMsgId,
      sessionId,
      role: 'assistant',
      content: `收到你的需求：「${content.slice(0, 50)}${content.length > 50 ? '…' : ''}」。\n\n根据分析，我注意到以下几个要点：\n\n1. 该需求涉及核心业务流程\n2. 需要考虑异常路径处理\n3. 建议补充验收标准\n\n以上为初步分析，详细结论请查看右侧结构化结论面板。`,
      status: 'complete',
      structuredExtractionStatus: 'succeeded',
      turnContextNote: null,
      createdAt: nowISO(),
    };

    // Append messages
    const existingMsgs = this.messages.get(sessionId) ?? [];
    this.messages.set(sessionId, [...existingMsgs, userMsg, assistantMsg]);

    // Update message count
    const msgCount = (this.messages.get(sessionId) ?? []).length;
    this.sessions.set(sessionId, { ...s, messageCount: msgCount, updatedAt: nowISO() });

    const turn: BrainstormTurnView = {
      id: turnId,
      sessionId,
      userMessage: userMsg,
      assistantMessage: assistantMsg,
      conclusionDeltaIds: [],
      status: 'completed',
      createdAt: nowISO(),
    };

    return turn;
  }

  async cancelRun(sessionId: string, _turnId: string): Promise<void> {
    await delay();
    void _turnId;
    void this.requireSession(sessionId);
    this.activeTurns.delete(sessionId);
    // Mark the last assistant message as cancelled
    const msgs = this.messages.get(sessionId) ?? [];
    if (msgs.length > 0) {
      const last = msgs[msgs.length - 1];
      if (last.role === 'assistant') {
        const cancelled: AssistantMessageView = {
          ...last,
          status: 'cancelled',
          structuredExtractionStatus: null,
        };
        msgs[msgs.length - 1] = cancelled;
      }
    }
  }

  async retryStructuredExtraction(
    sessionId: string,
    _turnId: string,
  ): Promise<BrainstormTurnView> {
    await delay();
    void _turnId;
    void this.requireSession(sessionId);
    const msgs = this.messages.get(sessionId) ?? [];
    // Find the last assistant message with failed extraction
    const lastAssistantIdx = msgs.length - 1;
    if (
      lastAssistantIdx >= 0 &&
      msgs[lastAssistantIdx].role === 'assistant' &&
      msgs[lastAssistantIdx].structuredExtractionStatus === 'failed'
    ) {
      const fixed: AssistantMessageView = {
        ...msgs[lastAssistantIdx],
        structuredExtractionStatus: 'succeeded',
        content:
          msgs[lastAssistantIdx].content +
          '\n\n---\n✅ 结构化结论已重新整理完成',
      };
      msgs[lastAssistantIdx] = fixed;
    }

    const turn: BrainstormTurnView = {
      id: nextId(),
      sessionId,
      userMessage: msgs[lastAssistantIdx - 1] ?? {
        id: nextId(),
        sessionId,
        role: 'user',
        content: '',
        status: 'complete',
        structuredExtractionStatus: null,
        turnContextNote: null,
        createdAt: nowISO(),
      },
      assistantMessage: msgs[lastAssistantIdx] ?? null,
      conclusionDeltaIds: [],
      status: 'completed',
      createdAt: nowISO(),
    };

    return turn;
  }

  // ── Conclusions ──

  async listConclusions(sessionId: string): Promise<ConclusionItemView[]> {
    await delay();
    this.requireSession(sessionId);
    return this.conclusions.get(sessionId) ?? [];
  }

  async confirmConclusion(
    sessionId: string,
    itemId: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    await delay();
    this.requireSession(sessionId);
    const items = this.conclusions.get(sessionId) ?? [];
    const item = items.find((c) => c.id === itemId);
    if (!item) throw new AssistantApiError('CONCLUSION_NOT_FOUND', '结论条目不存在');
    if (this.scenario === 'conflict') {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion + 1,
      );
    }
    if (item.rowVersion !== expectedRowVersion) {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion,
      );
    }
    const updated: ConclusionItemView = {
      ...item,
      status: 'confirmed',
      rowVersion: item.rowVersion + 1,
      updatedAt: nowISO(),
    };
    const idx = items.findIndex((c) => c.id === itemId);
    items[idx] = updated;
    return updated;
  }

  async editConclusion(
    sessionId: string,
    itemId: string,
    content: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    await delay();
    this.requireSession(sessionId);
    const items = this.conclusions.get(sessionId) ?? [];
    const item = items.find((c) => c.id === itemId);
    if (!item) throw new AssistantApiError('CONCLUSION_NOT_FOUND', '结论条目不存在');
    if (this.scenario === 'conflict') {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion + 1,
      );
    }
    if (item.rowVersion !== expectedRowVersion) {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion,
      );
    }
    const updated: ConclusionItemView = {
      ...item,
      content,
      rowVersion: item.rowVersion + 1,
      updatedAt: nowISO(),
    };
    const idx = items.findIndex((c) => c.id === itemId);
    items[idx] = updated;
    return updated;
  }

  async discardConclusion(
    sessionId: string,
    itemId: string,
    expectedRowVersion: number,
  ): Promise<void> {
    await delay();
    this.requireSession(sessionId);
    const items = this.conclusions.get(sessionId) ?? [];
    const item = items.find((c) => c.id === itemId);
    if (!item) throw new AssistantApiError('CONCLUSION_NOT_FOUND', '结论条目不存在');
    if (this.scenario === 'conflict') {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion + 1,
      );
    }
    if (item.rowVersion !== expectedRowVersion) {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion,
      );
    }
    this.conclusions.set(
      sessionId,
      items.filter((c) => c.id !== itemId),
    );
  }

  async listRevisions(
    sessionId: string,
    itemId: string,
  ): Promise<ConclusionRevisionView[]> {
    await delay();
    this.requireSession(sessionId);
    return this.revisions.get(itemId) ?? [];
  }

  async adoptRevision(
    sessionId: string,
    itemId: string,
    _revisionId: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    await delay();
    void _revisionId;
    this.requireSession(sessionId);
    const items = this.conclusions.get(sessionId) ?? [];
    const item = items.find((c) => c.id === itemId);
    if (!item) throw new AssistantApiError('CONCLUSION_NOT_FOUND', '结论条目不存在');
    if (this.scenario === 'conflict') {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion + 1,
      );
    }
    if (item.rowVersion !== expectedRowVersion) {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion,
      );
    }
    if (!item.proposedChange) {
      throw new AssistantApiError('REVISION_ALREADY_RESOLVED', '该修订建议已被处理');
    }
    const updated: ConclusionItemView = {
      ...item,
      content: item.proposedChange.proposedContent,
      status: item.proposedChange.proposedStatus,
      proposedChange: null,
      rowVersion: item.rowVersion + 1,
      updatedAt: nowISO(),
    };
    const idx = items.findIndex((c) => c.id === itemId);
    items[idx] = updated;
    return updated;
  }

  async rejectRevision(
    sessionId: string,
    itemId: string,
    _revisionId: string,
  ): Promise<void> {
    await delay();
    void _revisionId;
    this.requireSession(sessionId);
    const items = this.conclusions.get(sessionId) ?? [];
    const item = items.find((c) => c.id === itemId);
    if (!item) throw new AssistantApiError('CONCLUSION_NOT_FOUND', '结论条目不存在');
    if (!item.proposedChange) {
      throw new AssistantApiError('REVISION_ALREADY_RESOLVED', '该修订建议已被处理');
    }
    const updated: ConclusionItemView = {
      ...item,
      proposedChange: null,
      rowVersion: item.rowVersion + 1,
      updatedAt: nowISO(),
    };
    const idx = items.findIndex((c) => c.id === itemId);
    items[idx] = updated;
  }

  async resolveClarification(
    sessionId: string,
    itemId: string,
    resolution: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView> {
    await delay();
    this.requireSession(sessionId);
    const items = this.conclusions.get(sessionId) ?? [];
    const item = items.find((c) => c.id === itemId);
    if (!item) throw new AssistantApiError('CONCLUSION_NOT_FOUND', '结论条目不存在');
    if (this.scenario === 'conflict') {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion + 1,
      );
    }
    if (item.rowVersion !== expectedRowVersion) {
      throw new AssistantApiError(
        'CONCLUSION_ROW_VERSION_CONFLICT',
        '数据已被其他操作修改，已刷新',
        item.rowVersion,
      );
    }
    const updated: ConclusionItemView = {
      ...item,
      status: 'confirmed',
      content: `${item.content}\n\n---\n📝 澄清回复：${resolution}`,
      rowVersion: item.rowVersion + 1,
      updatedAt: nowISO(),
    };
    const idx = items.findIndex((c) => c.id === itemId);
    items[idx] = updated;
    return updated;
  }

  // ── Context ──

  async listContextSelections(
    sessionId: string,
  ): Promise<ContextSelectionView[]> {
    await delay();
    this.requireSession(sessionId);
    return this.contextSelections.get(sessionId) ?? [];
  }

  async addContextSelection(
    sessionId: string,
    params: {
      contextType: 'document_version' | 'requirement_version';
      resourceId: string;
    },
  ): Promise<ContextSelectionView> {
    await delay();
    const s = this.requireSession(sessionId);
    if (s.mode === 'temporary') {
      throw new AssistantApiError(
        'TEMPORARY_SESSION_CONTEXT_FORBIDDEN',
        '临时会话不支持选择项目资料',
      );
    }
    const existing = this.contextSelections.get(sessionId) ?? [];
    if (existing.some((c) => c.resourceId === params.resourceId)) {
      throw new AssistantApiError('CONTEXT_ALREADY_SELECTED', '该资料已在上下文中');
    }
    const sel: ContextSelectionView = {
      id: nextId(),
      sessionId,
      contextType: params.contextType,
      resourceId: params.resourceId,
      resourceLabel:
        params.contextType === 'document_version'
          ? `文档 ${params.resourceId.slice(0, 8)}`
          : `需求版本 ${params.resourceId.slice(0, 8)}`,
      isDefault: false,
      isTempAdded: true,
      isTempExcluded: false,
      available: true,
    };
    this.contextSelections.set(sessionId, [...existing, sel]);
    return sel;
  }

  async removeContextSelection(
    sessionId: string,
    selectionId: string,
  ): Promise<void> {
    await delay();
    this.requireSession(sessionId);
    const existing = this.contextSelections.get(sessionId) ?? [];
    this.contextSelections.set(
      sessionId,
      existing.filter((c) => c.id !== selectionId),
    );
  }
}
