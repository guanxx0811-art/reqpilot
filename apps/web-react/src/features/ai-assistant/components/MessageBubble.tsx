import { Button, Typography } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import type { AssistantMessageView } from '../schemas';
import styles from './MessageBubble.module.css';

interface MessageBubbleProps {
  message: AssistantMessageView;
  onRetryStructure?: () => void;
  isRetrying?: boolean;
}

export function MessageBubble({ message, onRetryStructure, isRetrying }: MessageBubbleProps) {
  const isUser = message.role === 'user';
  const isAssistant = message.role === 'assistant';
  const isSystem = message.role === 'system';
  const isFailed = message.status === 'failed';
  const isCancelled = message.status === 'cancelled';
  const structureFailed =
    message.structuredExtractionStatus === 'failed';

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

      <Typography.Paragraph
        style={{ margin: 0, whiteSpace: 'pre-wrap' }}
      >
        {message.content}
      </Typography.Paragraph>

      <div className={styles.bubbleMeta}>
        <span>{new Date(message.createdAt).toLocaleTimeString('zh-CN')}</span>

        {isCancelled && (
          <span style={{ color: 'var(--rp-secondary)' }}>已取消生成</span>
        )}

        {isFailed && (
          <span style={{ color: 'var(--rp-error, #f04438)' }}>发送失败</span>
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
