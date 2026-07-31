import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Result, Button, Tabs, Tooltip } from 'antd';
import { ExportOutlined, SnippetsOutlined } from '@ant-design/icons';
import { useSessions } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { SessionSidebar } from '../components/SessionSidebar';
import { ConversationPanel } from '../components/ConversationPanel';
import { StructuredConclusionPanel } from '../components/StructuredConclusionPanel';
import { ContextSelectionPanel } from '../components/ContextSelectionPanel';
import styles from './AssistantPage.module.css';

export function AssistantPage() {
  const [searchParams] = useSearchParams();
  const projectId = searchParams.get('project_id') ?? undefined;
  const [selectedSessionId, setSelectedSessionId] = useState<string | undefined>(
    undefined,
  );

  const { data: sessions, isLoading: sessionsLoading } = useSessions(
    projectId ? { projectId } : {},
  );

  // Auto-select first session if none selected and sessions load
  useEffect(() => {
    if (!selectedSessionId && sessions && sessions.length > 0) {
      setSelectedSessionId(sessions[0].id);
    }
  }, [sessions, selectedSessionId]);

  // Validate project_id is a UUID if provided
  const projectIdIsValid =
    !projectId ||
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
      projectId,
    );

  // ── Invalid project_id ──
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

  // ── Page loading ──
  if (sessionsLoading) {
    return <LoadingState fullPage tip="加载会话列表…" />;
  }

  return (
    <div className={styles.page}>
      {/* Mock API notice */}
      <div
        className={styles.mockNotice}
        style={{
          position: 'fixed',
          bottom: 0,
          left: 0,
          right: 0,
          zIndex: 1000,
        }}
      >
        ⚡ 当前使用 Mock API 演示，尚未接入真实后端 · 流式输出（streaming）尚未实现
      </div>

      {/* Session sidebar */}
      <div className={styles.sidebar}>
        <SessionSidebar
          selectedSessionId={selectedSessionId}
          projectId={projectId}
          onSelectSession={setSelectedSessionId}
        />
      </div>

      {/* Conversation workspace */}
      <div className={styles.conversation}>
        {selectedSessionId ? (
          <ConversationPanel sessionId={selectedSessionId} />
        ) : (
          <div className={styles.welcome}>
            <div style={{ textAlign: 'center' }}>
              <p style={{ fontSize: 18, fontWeight: 500, color: 'var(--rp-title)' }}>
                欢迎使用 AI 需求助手
              </p>
              <p style={{ color: 'var(--rp-secondary)' }}>
                请从左侧创建或选择一个会话开始
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Analysis workspace */}
      <div className={styles.analysis}>
        {selectedSessionId ? (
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
                      <StructuredConclusionPanel sessionId={selectedSessionId} />
                    </div>
                  ),
                },
                {
                  key: 'context',
                  label: '上下文选择',
                  children: (
                    <div style={{ flex: 1, overflow: 'hidden', height: 'calc(100vh - 120px)' }}>
                      <ContextSelectionPanel sessionId={selectedSessionId} />
                    </div>
                  ),
                },
              ]}
            />
            <div
              style={{
                padding: '8px 16px',
                borderTop: '1px solid var(--rp-normal-border)',
                display: 'flex',
                gap: 8,
              }}
            >
              <Tooltip title="后续阶段开放">
                <Button
                  size="small"
                  icon={<ExportOutlined />}
                  disabled
                  style={{ flex: 1 }}
                >
                  导出
                </Button>
              </Tooltip>
              <Tooltip title="后续阶段开放">
                <Button
                  size="small"
                  icon={<SnippetsOutlined />}
                  disabled
                  style={{ flex: 1 }}
                >
                  创建工作单
                </Button>
              </Tooltip>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
