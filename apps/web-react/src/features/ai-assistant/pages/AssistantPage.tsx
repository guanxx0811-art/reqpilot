import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Result, Button } from 'antd';
import { useSessions } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { SessionSidebar } from '../components/SessionSidebar';
import { AssistantHeader } from '../components/AssistantHeader';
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
          <>
            <AssistantHeader sessionId={selectedSessionId} />
            <div
              style={{
                flex: 1,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--rp-secondary)',
                fontSize: 14,
              }}
            >
              <div style={{ textAlign: 'center' }}>
                <p style={{ fontSize: 18, fontWeight: 500, color: 'var(--rp-title)' }}>
                  开始需求分析对话
                </p>
                <p>在下方输入框中描述您的需求，AI 将帮助您分析</p>
                <p style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
                  （对话组件将在 Task 3 中实现）
                </p>
              </div>
            </div>
          </>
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

      {/* Analysis workspace (placeholder for Task 4) */}
      <div className={styles.analysis}>
        {selectedSessionId ? (
          <div
            style={{
              padding: 20,
              color: 'var(--rp-secondary)',
              fontSize: 13,
              textAlign: 'center',
            }}
          >
            结构化结论和上下文选择面板将在 Task 4 中实现
          </div>
        ) : null}
      </div>
    </div>
  );
}
