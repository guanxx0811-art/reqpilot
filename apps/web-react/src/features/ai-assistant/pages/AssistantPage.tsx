import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Result, Button, Tabs, Drawer } from 'antd';
import { MenuOutlined, MessageOutlined } from '@ant-design/icons';
import { useSessions } from '../hooks';
import { useEnsureSession } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { SessionSidebar } from '../components/SessionSidebar';
import { ConversationPanel } from '../components/ConversationPanel';
import { MessageComposer } from '../components/MessageComposer';
import { StructuredConclusionPanel } from '../components/StructuredConclusionPanel';
import { ContextSelectionPanel } from '../components/ContextSelectionPanel';
import styles from './AssistantPage.module.css';

export function AssistantPage() {
  const [searchParams] = useSearchParams();
  const projectId = searchParams.get('project_id') ?? undefined;
  const [selectedSessionId, setSelectedSessionId] = useState<string | undefined>(
    undefined,
  );
  const [drawerOpen, setDrawerOpen] = useState(false);

  const { data: sessions, isLoading: sessionsLoading } = useSessions(
    projectId ? { projectId } : {},
  );

  const {
    ensureAndSend,
    isCreating,
    isSending: isWelcomeSending,
    error: welcomeError,
    createdSessionId,
  } = useEnsureSession();

  // ── Auto-select first session (only on first load with existing sessions) ──
  useEffect(() => {
    if (!selectedSessionId && sessions && sessions.length > 0) {
      setSelectedSessionId(sessions[0].id);
    }
  }, [sessions, selectedSessionId]);

  // ── After welcome send creates a session, select it ──
  const handleWelcomeSend = useCallback(
    async (content: string) => {
      try {
        await ensureAndSend(content);
      } catch {
        // error already set in hook — keep draft visible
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
  }, []);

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

  return (
    <div className={styles.page}>
      {/* Mock API notice — full-width top banner */}
      <div className={styles.mockNotice}>
        Mock API 演示 · 暂未接入真实后端和流式输出
      </div>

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

      {/* ── Main content row ── */}
      <div className={styles.main}>
        {/* Conversation column */}
        <div className={hasSession ? styles.conversation : styles.conversationFull}>
          {/* Header */}
          <div className={styles.headerBar}>
          <div className={styles.headerLeft}>
            <Button
              type="text"
              icon={<MenuOutlined />}
              onClick={() => setDrawerOpen(true)}
              aria-label="打开会话列表"
            />
            <div className={styles.headerInfo}>
              <div className={styles.headerTitle}>
                <MessageOutlined style={{ marginRight: 8 }} />
                AI 需求助手
              </div>
              <div className={styles.headerSubtitle}>
                通过对话梳理需求并形成结构化结论
              </div>
            </div>
          </div>
        </div>

        {/* ── Welcome (no session) ── */}
        {!hasSession && (
          <div className={styles.welcome}>
            <div className={styles.welcomeContent}>
              <h1 className={styles.welcomeTitle}>开始梳理你的需求</h1>
              <p className={styles.welcomeDesc}>
                描述业务背景、目标或当前问题，AI
                会通过对话帮助你澄清需求并整理结构化结论
              </p>
              {welcomeError && (
                <div className={styles.welcomeError}>
                  {welcomeError}
                </div>
              )}
              <div className={styles.welcomeComposer}>
                <MessageComposer
                  onSend={handleWelcomeSend}
                  isSending={isCreating || isWelcomeSending}
                  disabled={isCreating || isWelcomeSending}
                />
              </div>
            </div>
          </div>
        )}

        {/* ── Active session ── */}
        {hasSession && (
          <ConversationPanel sessionId={selectedSessionId!} />
        )}
        </div>{/* conversation column */}

        {/* ── Analysis panel (only with active session, INSIDE main row) ── */}
        {hasSession && (
          <div className={styles.analysis}>
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              height: '100%',
              overflow: 'hidden',
            }}
          >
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
                    <div style={{ flex: 1, overflow: 'hidden', height: 'calc(100vh - 120px)' }}>
                      <StructuredConclusionPanel sessionId={selectedSessionId!} />
                    </div>
                  ),
                },
                {
                  key: 'context',
                  label: '上下文选择',
                  children: (
                    <div style={{ flex: 1, overflow: 'hidden', height: 'calc(100vh - 120px)' }}>
                      <ContextSelectionPanel sessionId={selectedSessionId!} />
                    </div>
                  ),
                },
              ]}
            />
          </div>
        </div>
      )}
      </div>
    </div>
  );
}
