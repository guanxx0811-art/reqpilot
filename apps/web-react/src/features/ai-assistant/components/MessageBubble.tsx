import { Button, Typography } from 'antd';
import { ReloadOutlined, LoadingOutlined } from '@ant-design/icons';
import type { AssistantMessageView } from '../schemas';
import styles from './MessageBubble.module.css';

interface MessageBubbleProps {
  message: AssistantMessageView;
  onRetryStructure?: () => void;
  isRetrying?: boolean;
}

/** client-only ID 前缀：乐观更新的临时消息 */
function isOptimistic(id: string): boolean {
  return id.startsWith('client-');
}

/** client-only loading 占位：AI 回复的加载状态 */
function isOptimisticLoading(id: string): boolean {
  return id.startsWith('client-loading-');
}

export function MessageBubble({ message, onRetryStructure, isRetrying }: MessageBubbleProps) {
  const isUser = message.role === 'user';
  const isAssistant = message.role === 'assistant';
  const isSystem = message.role === 'system';
  const isFailed = message.status === 'failed';
  const isCancelled = message.status === 'cancelled';
  const structureFailed =
    message.structuredExtractionStatus === 'failed';
  const optimistic = isOptimistic(message.id);
  const optimisticLoading = isOptimisticLoading(message.id);

  let bubbleClass = styles.assistantBubble;
  if (isUser) bubbleClass = styles.userBubble;
  if (isSystem) bubbleClass = styles.systemBubble;

  return (
    <div className={`${styles.bubble} ${bubbleClass}`}>
      {message.turnContextNote && (
        <div className={styles.turnContextNote}>
          本轮上下文：{message.turnContextNote}
        </div>
      )}

      {optimisticLoading && isAssistant ? (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 0' }}>
          <LoadingOutlined style={{ fontSize: 16, color: 'var(--rp-primary, #1677ff)' }} />
          <span style={{ color: 'var(--rp-secondary, #667085)', fontSize: 13 }}>
            正在分析...
          </span>
        </div>
      ) : (
        <Typography.Paragraph
          style={{ margin: 0, whiteSpace: 'pre-wrap' }}
        >
          {message.content}
        </Typography.Paragraph>
      )}

      <div className={styles.bubbleMeta}>
        {optimistic && isUser ? (
          <span style={{ color: 'var(--rp-secondary, #667085)' }}>发送中...</span>
        ) : (
          <span>{new Date(message.createdAt).toLocaleTimeString('zh-CN')}</span>
        )}

        {isCancelled && !optimistic && (
          <span style={{ color: 'var(--rp-secondary)' }}>已取消生成</span>
        )}

        {isFailed && (
          <span style={{ color: 'var(--rp-error, #f04438)' }}>
            {optimistic ? '发送失败，可重试' : '发送失败'}
          </span>
        )}
      </div>

      {structureFailed && isAssistant && (
        <div className={styles.failedBanner}>
          <span>⚠ 本轮结论整理失败</span>
          {onRetryStructure && (
            <Button
              size="small"
              icon={<ReloadOutlined />}
              loading={isRetrying}
              onClick={onRetryStructure}
              aria-label="重新整理"
            >
              重新整理
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
