import { Skeleton } from 'antd';
import { useMessages, useSession, useSendTurn, useCancelRun, useRetryStructuredExtraction } from '../hooks';
import { ErrorState } from '@/components/ErrorState';
import { MessageBubble } from './MessageBubble';
import { MessageComposer } from './MessageComposer';
import { AssistantStatusBanner } from './AssistantStatusBanner';
import styles from './ConversationPanel.module.css';

interface ConversationPanelProps {
  sessionId: string;
}

export function ConversationPanel({ sessionId }: ConversationPanelProps) {
  const { data: session } = useSession(sessionId);
  const { data: messages, isLoading, isError, refetch } = useMessages(sessionId);
  const sendTurn = useSendTurn();
  const cancelRun = useCancelRun();
  const retryStructure = useRetryStructuredExtraction();

  const isArchived = session?.status === 'archived';
  const isSending = sendTurn.isPending;

  const handleSend = (content: string) => {
    sendTurn.mutate({ sessionId, content });
  };

  const handleCancel = () => {
    // Use a placeholder turnId for mock
    cancelRun.mutate({ sessionId, turnId: 'current' });
  };

  const handleRetryStructure = (turnId: string) => {
    retryStructure.mutate({ sessionId, turnId });
  };

  // ── Messages loading ──
  if (isLoading) {
    return (
      <div className={styles.panel}>
        <div className={styles.messageList}>
          <Skeleton active paragraph={{ rows: 3 }} />
          <Skeleton active paragraph={{ rows: 2 }} />
        </div>
      </div>
    );
  }

  // ── Messages error ──
  if (isError) {
    return (
      <div className={styles.panel}>
        <ErrorState message="加载消息失败" onRetry={() => refetch()} />
      </div>
    );
  }

  // ── Empty (no messages yet) ──
  if (!messages || messages.length === 0) {
    return (
      <div className={styles.panel}>
        {isArchived && (
          <AssistantStatusBanner type="archived" />
        )}
        <div className={styles.welcome}>
          <div>
            <h3>开始需求分析对话</h3>
            <p>在下方输入框中描述您的需求</p>
            <p>AI 将基于项目上下文分析并生成结构化结论</p>
          </div>
        </div>
        <div className={styles.composerArea}>
          <MessageComposer
            onSend={handleSend}
            onCancel={handleCancel}
            isSending={isSending}
            disabled={isArchived}
            disabledReason={isArchived ? '此会话已归档，只读' : undefined}
          />
        </div>
      </div>
    );
  }

  return (
    <div className={styles.panel}>
      {isArchived && (
        <AssistantStatusBanner type="archived" />
      )}

      <div className={styles.messageList} role="log" aria-live="polite">
        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            message={msg}
            onRetryStructure={
              msg.structuredExtractionStatus === 'failed'
                ? () => handleRetryStructure('current')
                : undefined
            }
            isRetrying={retryStructure.isPending}
          />
        ))}

        {isSending && (
          <Skeleton
            active
            paragraph={{ rows: 2 }}
            style={{ maxWidth: '75%', padding: '10px 14px' }}
          />
        )}
      </div>

      <div className={styles.composerArea}>
        <MessageComposer
          onSend={handleSend}
          onCancel={handleCancel}
          isSending={isSending}
          disabled={isArchived}
          disabledReason={isArchived ? '此会话已归档，只读' : undefined}
        />
      </div>
    </div>
  );
}
