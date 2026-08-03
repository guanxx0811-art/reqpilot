import type {
  AssistantSessionView,
  AssistantMessageView,
  ConclusionItemView,
  ConclusionRevisionView,
  ContextSelectionView,
  BrainstormTurnView,
} from '../schemas';

export interface BrainstormAssistantApi {
  // ── Sessions（7 methods） ──
  listSessions(params: { projectId?: string; search?: string }): Promise<AssistantSessionView[]>;
  createTemporarySession(projectId?: string): Promise<AssistantSessionView>;
  getSession(sessionId: string): Promise<AssistantSessionView>;
  renameSession(sessionId: string, title: string): Promise<AssistantSessionView>;
  archiveSession(sessionId: string): Promise<AssistantSessionView>;
  restoreSession(sessionId: string): Promise<AssistantSessionView>;
  deleteSession(sessionId: string): Promise<void>;

  // ── Messages / Turns（4 methods） ──
  listMessages(sessionId: string): Promise<AssistantMessageView[]>;
  sendTurn(sessionId: string, content: string): Promise<BrainstormTurnView>;
  cancelRun(sessionId: string, turnId: string): Promise<void>;
  retryStructuredExtraction(sessionId: string, turnId: string): Promise<BrainstormTurnView>;

  // ── Conclusions（8 methods） ──
  listConclusions(sessionId: string): Promise<ConclusionItemView[]>;
  confirmConclusion(
    sessionId: string,
    itemId: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView>;
  editConclusion(
    sessionId: string,
    itemId: string,
    content: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView>;
  discardConclusion(
    sessionId: string,
    itemId: string,
    expectedRowVersion: number,
  ): Promise<void>;
  listRevisions(
    sessionId: string,
    itemId: string,
  ): Promise<ConclusionRevisionView[]>;
  adoptRevision(
    sessionId: string,
    itemId: string,
    revisionId: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView>;
  rejectRevision(
    sessionId: string,
    itemId: string,
    revisionId: string,
  ): Promise<void>;
  resolveClarification(
    sessionId: string,
    itemId: string,
    resolution: string,
    expectedRowVersion: number,
  ): Promise<ConclusionItemView>;

  // ── Context（3 methods） ──
  listContextSelections(sessionId: string): Promise<ContextSelectionView[]>;
  addContextSelection(
    sessionId: string,
    params: {
      contextType: 'document_version' | 'requirement_version';
      resourceId: string;
    },
  ): Promise<ContextSelectionView>;
  removeContextSelection(sessionId: string, selectionId: string): Promise<void>;
}
