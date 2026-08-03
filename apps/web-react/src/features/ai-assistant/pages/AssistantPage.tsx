import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Result, Button, Tabs, Drawer, Segmented, message } from 'antd';
import { HistoryOutlined } from '@ant-design/icons';
import { useSessions, useMessages, useSendTurn, useCreateTemporarySession } from '../hooks';
import { useEnsureSession } from '../hooks';
import { useGenerateStories } from '../story-hooks';
import { getApiMode } from '../api/http-client';
import { LoadingState } from '@/components/LoadingState';
import { SessionSidebar } from '../components/SessionSidebar';
import { ConversationPanel } from '../components/ConversationPanel';
import { MessageComposer } from '../components/MessageComposer';
import { StructuredConclusionPanel } from '../components/StructuredConclusionPanel';
import { ContextSelectionPanel } from '../components/ContextSelectionPanel';
import { ReadinessIndicator } from '../components/ReadinessIndicator';
import { GenerationConfirmModal } from '../components/GenerationConfirmModal';
import { StoryWorkspace } from '../components/StoryWorkspace';
import { useSetStorySessionId } from '../story-context';
import styles from './AssistantPage.module.css';

export function AssistantPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const projectId = searchParams.get('project_id') ?? undefined;
  const urlSessionId = searchParams.get('session_id') ?? undefined;
  const [selectedSessionId, setSelectedSessionId] = useState<string | undefined>(
    urlSessionId,
  );
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [assistantMode, setAssistantMode] = useState<'chat' | 'stories'>('chat');
  const [confirmModalOpen, setConfirmModalOpen] = useState(false);

  const { data: sessions, isLoading: sessionsLoading } = useSessions(
    projectId ? { projectId } : {},
  );

  const generateMutation = useGenerateStories();
  const createTempSession = useCreateTemporarySession();
  const [justGeneratedCount, setJustGeneratedCount] = useState<number | null>(null);
  const setStorySessionId = useSetStorySessionId();

  // ── Sync active session ID for Story HTTP adapter ──
  useEffect(() => {
    setStorySessionId(selectedSessionId ?? null);
  }, [selectedSessionId, setStorySessionId]);

  // ── Messages for the active session (disabled when no session) ──
  const { data: messages } = useMessages(selectedSessionId);

  const {
    ensureAndSend,
    isCreating,
    isSending: isWelcomeSending,
    error: welcomeError,
    createdSessionId,
  } = useEnsureSession(projectId);

  // ── For sending to an existing empty session ──
  const sendTurn = useSendTurn();
  const isSessionSending = sendTurn.isPending;

  // ── Auto-select: prefer URL session_id, fallback to most-recently-updated ──
  useEffect(() => {
    if (!sessions || sessions.length === 0) return;
    // If URL has session_id and it exists in the list, use it
    if (urlSessionId && sessions.some((s) => s.id === urlSessionId)) {
      if (selectedSessionId !== urlSessionId) {
        setSelectedSessionId(urlSessionId);
      }
      return;
    }
    // Otherwise pick the most recently updated (sessions[0])
    if (!selectedSessionId) {
      setSelectedSessionId(sessions[0].id);
    }
  }, [sessions, selectedSessionId, urlSessionId]);

  // ── After welcome send creates a session, select it ──
  const handleWelcomeSend = useCallback(
    async (content: string) => {
      try {
        await ensureAndSend(content);
      } catch {
        // error stays in hook — draft preserved
      }
    },
    [ensureAndSend],
  );

  // ── When welcome send succeeds, select the new session ──
  useEffect(() => {
    if (createdSessionId && !selectedSessionId) {
      setSelectedSessionId(createdSessionId);
    }
  }, [createdSessionId, selectedSessionId]);

  // ── Handle session selection from drawer ──
  const handleSelectSession = useCallback((sessionId: string) => {
    setSelectedSessionId(sessionId);
    setDrawerOpen(false);
    const next = new URLSearchParams(searchParams);
    next.set('session_id', sessionId);
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  // ── Generation (stay in chat mode, offer "View Stories" action) ──
  const handleGenerate = useCallback(
    (acknowledgePartial?: boolean) => {
      if (!selectedSessionId) return;
      if (acknowledgePartial) {
        setConfirmModalOpen(true);
        return;
      }
      generateMutation.mutate(
        { sessionId: selectedSessionId },
        {
          onSuccess: (batch) => {
            message.success(`已生成 ${batch.storyCount} 条 User Stories`);
            setJustGeneratedCount(batch.storyCount);
          },
          onError: (e) => {
            message.error(e instanceof Error ? e.message : '生成失败');
          },
        },
      );
    },
    [selectedSessionId, generateMutation],
  );

  const handleConfirmGenerate = useCallback(() => {
    if (!selectedSessionId) return;
    setConfirmModalOpen(false);
    generateMutation.mutate(
      { sessionId: selectedSessionId, acknowledgePartial: true },
      {
        onSuccess: (batch) => {
          message.success(`已生成 ${batch.storyCount} 条 User Stories`);
          setJustGeneratedCount(batch.storyCount);
        },
        onError: (e) => {
          message.error(e instanceof Error ? e.message : '生成失败');
        },
      },
    );
  }, [selectedSessionId, generateMutation]);

  const handleViewStories = useCallback(() => {
    setJustGeneratedCount(null);
    setAssistantMode('stories');
  }, []);

  // ── Handle message send from empty session (state B) ──
  const handleEmptySessionSend = useCallback(
    (content: string) => {
      if (!selectedSessionId) return;
      sendTurn.mutate(
        { sessionId: selectedSessionId, content },
        {
          onError: () => {
            // draft preserved in textarea (value not cleared on error)
          },
        },
      );
    },
    [selectedSessionId, sendTurn],
  );

  // ── Handle message send in formal conversation (state C) ──
  const handleChatSend = useCallback(
    (content: string) => {
      if (!selectedSessionId) return;
      sendTurn.mutate({ sessionId: selectedSessionId, content });
    },
    [selectedSessionId, sendTurn],
  );

  // ── Validate project_id ──
  const projectIdIsValid =
    !projectId ||
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
      projectId,
    );

  if (projectId && !projectIdIsValid) {
    return (
      <Result
        status="error"
        title="无效的项目标识"
        subTitle="project_id 格式不正确，请从项目中心重新进入"
        extra={
          <Button type="primary" href="/projects">
            返回项目中心
          </Button>
        }
      />
    );
  }

  if (sessionsLoading) {
    return <LoadingState fullPage tip="加载会话列表…" />;
  }

  const hasSession = !!selectedSessionId;
  const hasMessages = !!(messages && messages.length > 0);

  // ── Render helper: welcome content (state A + state B) ──
  const renderWelcome = (
    title: string,
    subtitle: string,
    showError: boolean,
    onSend: (content: string) => void,
    composerAutoFocus: boolean,
  ) => (
    <div className={styles.welcome}>
      <div className={styles.welcomeContent}>
        <h1 className={styles.welcomeTitle}>{title}</h1>
        <p className={styles.welcomeDesc}>{subtitle}</p>
        {showError && welcomeError && (
          <div className={styles.welcomeError}>{welcomeError}</div>
        )}
        <div className={styles.welcomeComposer}>
          <MessageComposer
            onSend={onSend}
            isSending={isCreating || isWelcomeSending || isSessionSending}
            disabled={isCreating || isWelcomeSending || isSessionSending}
            autoFocus={composerAutoFocus}
          />
        </div>
      </div>
    </div>
  );

  return (
    <div className={styles.page}>
      {/* API mode notice — only show in mock mode */}
      {getApiMode() !== 'http' && (
        <div className={styles.mockNotice}>
          Mock API 演示 · 暂未接入真实后端
        </div>
      )}

      {/* Session Drawer */}
      <Drawer
        title={null}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        width={310}
        styles={{ body: { padding: 0 } }}
      >
        <SessionSidebar
          selectedSessionId={selectedSessionId}
          projectId={projectId}
          onSelectSession={handleSelectSession}
        />
      </Drawer>

      {/* ── Shared Header ── */}
      <div className={styles.headerBar}>
        <div className={styles.headerLeft}>
          <button
            className={styles.headerHistoryBtn}
            onClick={() => setDrawerOpen(true)}
            aria-label="会话历史"
            title="会话历史"
          >
            <HistoryOutlined />
          </button>
          <div className={styles.headerInfo}>
            <div className={styles.headerTitle}>AI 需求助手</div>
            <div className={styles.headerSubtitle}>
              {assistantMode === 'chat'
                ? '通过对话梳理需求并形成结构化结论'
                : 'User Stories 工作区'}
            </div>
          </div>
          <div className={styles.modeSwitch}>
            <Segmented
              options={[
                { label: '对话', value: 'chat' },
                { label: 'User Stories', value: 'stories' },
              ]}
              value={assistantMode}
              onChange={(v) => setAssistantMode(v as 'chat' | 'stories')}
              aria-label="工作模式"
            />
          </div>
        </div>
      </div>

      {/* ── State C: Chat mode with messages — shared Grid layout ── */}
      {hasSession && hasMessages && assistantMode === 'chat' && (
        <div className={styles.chatGrid}>
          <div className={styles.chatMessages}>
            <ConversationPanel sessionId={selectedSessionId!} hideComposer />
          </div>
          <div className={styles.analysisTabs}>
            <Tabs
              defaultActiveKey="conclusions"
              size="small"
              style={{ flex: 1, display: 'flex', flexDirection: 'column' }}
              tabBarStyle={{ padding: '0 16px', marginBottom: 0 }}
              items={[
                {
                  key: 'conclusions',
                  label: '结构化结论',
                  children: (
                    <div style={{ flex: 1, overflow: 'auto', minHeight: 0 }}>
                      <StructuredConclusionPanel sessionId={selectedSessionId!} />
                    </div>
                  ),
                },
                {
                  key: 'context',
                  label: '上下文选择',
                  children: (
                    <div style={{ flex: 1, overflow: 'auto', minHeight: 0 }}>
                      <ContextSelectionPanel sessionId={selectedSessionId!} />
                    </div>
                  ),
                },
              ]}
            />
          </div>
          <div className={styles.chatComposer}>
            <MessageComposer
              onSend={handleChatSend}
              isSending={isSessionSending}
              disabled={false}
            />
          </div>
          <div className={styles.analysisFooter}>
            <ReadinessIndicator
              sessionId={selectedSessionId!}
              onGenerate={handleGenerate}
              isGenerating={generateMutation.isPending}
            />
            <div className={styles.genSlot}>
              {justGeneratedCount !== null ? (
                <div className={styles.genBanner}>
                  <span>已生成 {justGeneratedCount} 条 User Stories</span>
                  <Button type="primary" size="small" onClick={handleViewStories}>
                    查看 User Stories
                  </Button>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      )}

      {/* ── Other states: flex layout ── */}
      {!(hasSession && hasMessages && assistantMode === 'chat') && (
        <div className={styles.main}>
          {/* Conversation column */}
          <div className={hasSession && assistantMode === 'chat' ? styles.conversation : styles.conversationFull}>
            {/* State A: no session — chat */}
            {!hasSession && assistantMode === 'chat' &&
              renderWelcome(
                '开始梳理你的需求',
                '描述业务背景、目标或当前问题，AI 会通过对话帮助你澄清需求并整理结构化结论',
                true,
                handleWelcomeSend,
                false,
              )}

            {/* State A-stories: no session — stories */}
            {!hasSession && assistantMode === 'stories' && (
              <div className={styles.welcome}>
                <div className={styles.welcomeContent}>
                  <h1 className={styles.welcomeTitle}>请选择一个需求会话</h1>
                  <p className={styles.welcomeDesc}>User Stories 基于需求对话生成。</p>
                  <div style={{ display: 'flex', gap: 8, justifyContent: 'center' }}>
                    <Button onClick={() => setDrawerOpen(true)}>选择历史会话</Button>
                    <Button
                      type="primary"
                      onClick={async () => {
                        try {
                          const s = await createTempSession.mutateAsync();
                          setSelectedSessionId(s.id);
                          setAssistantMode('chat');
                        } catch { /* ignore */ }
                      }}
                      loading={createTempSession.isPending}
                    >
                      开始新的需求对话
                    </Button>
                  </div>
                </div>
              </div>
            )}

            {/* State B: session selected, no messages — chat */}
            {hasSession && !hasMessages && assistantMode === 'chat' &&
              renderWelcome(
                '开始需求分析对话',
                '描述你的需求，AI 会通过追问帮助你补充目标、范围、规则与验收标准',
                false,
                handleEmptySessionSend,
                true,
              )}

            {/* ── User Stories mode (any active session) ── */}
            {hasSession && assistantMode === 'stories' && (
              <StoryWorkspace
                sessionId={selectedSessionId!}
                sessionMode={sessions?.find((s) => s.id === selectedSessionId)?.mode}
                onReturnToChat={() => setAssistantMode('chat')}
              />
            )}
          </div>

          {/* Analysis panel — in chat mode with active session but NO messages */}
          {hasSession && !hasMessages && assistantMode === 'chat' && (
            <div className={styles.analysis}>
              <div className={styles.analysisTabs}>
                <Tabs
                  defaultActiveKey="conclusions"
                  size="small"
                  style={{ flex: 1, display: 'flex', flexDirection: 'column' }}
                  tabBarStyle={{ padding: '0 16px', marginBottom: 0 }}
                  items={[
                    {
                      key: 'conclusions',
                      label: '结构化结论',
                      children: (
                        <div style={{ flex: 1, overflow: 'auto', minHeight: 0 }}>
                          <StructuredConclusionPanel sessionId={selectedSessionId!} />
                        </div>
                      ),
                    },
                    {
                      key: 'context',
                      label: '上下文选择',
                      children: (
                        <div style={{ flex: 1, overflow: 'auto', minHeight: 0 }}>
                          <ContextSelectionPanel sessionId={selectedSessionId!} />
                        </div>
                      ),
                    },
                  ]}
                />
              </div>
              <div className={styles.analysisFooter}>
                <ReadinessIndicator
                  sessionId={selectedSessionId!}
                  onGenerate={handleGenerate}
                  isGenerating={generateMutation.isPending}
                />
                <div className={styles.genSlot}>
                  {justGeneratedCount !== null ? (
                    <div className={styles.genBanner}>
                      <span>已生成 {justGeneratedCount} 条 User Stories</span>
                      <Button type="primary" size="small" onClick={handleViewStories}>
                        查看 User Stories
                      </Button>
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
      {/* Generation confirm modal */}
      {selectedSessionId && (
        <GenerationConfirmModal
          open={confirmModalOpen}
          sessionId={selectedSessionId}
          onConfirm={handleConfirmGenerate}
          onCancel={() => setConfirmModalOpen(false)}
          isGenerating={generateMutation.isPending}
        />
      )}
    </div>
  );
}
