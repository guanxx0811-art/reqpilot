import { Button, Spin } from 'antd';
import { CheckCircleOutlined, WarningOutlined, CloseCircleOutlined, ThunderboltOutlined } from '@ant-design/icons';
import { useReadiness } from '../story-hooks';
import styles from './ReadinessIndicator.module.css';

interface ReadinessIndicatorProps {
  sessionId: string;
  onGenerate: (acknowledgePartial?: boolean) => void;
  isGenerating: boolean;
}

export function ReadinessIndicator({
  sessionId,
  onGenerate,
  isGenerating,
}: ReadinessIndicatorProps) {
  const { data: readiness, isLoading } = useReadiness(sessionId);

  if (isLoading) {
    return (
      <div className={styles.container}>
        <Spin size="small" /> 检查生成准备度…
      </div>
    );
  }

  if (!readiness) return null;

  const { status, confirmedCount, aiSuggestedCount, clarificationCount, blockingReasons } = readiness;

  return (
    <div className={styles.container}>
      {status === 'ready' && (
        <div className={styles.readySection}>
          <div className={styles.summary}>
            <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 6 }} />
            分析充分，可以生成 User Stories
          </div>
          <div className={styles.counts}>
            <span className={styles.countItem}>✅ 已确认 {confirmedCount} 条</span>
            <span className={styles.countItem}>💡 AI 建议 {aiSuggestedCount} 条</span>
          </div>
          <Button
            type="primary"
            icon={<ThunderboltOutlined />}
            onClick={() => onGenerate()}
            loading={isGenerating}
            className={styles.generateBtn}
            size="small"
          >
            生成 User Stories
          </Button>
        </div>
      )}

      {status === 'partial' && (
        <div className={styles.partialSection}>
          <div className={styles.summary}>
            <WarningOutlined style={{ color: '#faad14', marginRight: 6 }} />
            部分内容待确认
          </div>
          <div className={styles.counts}>
            <span>✅ 已确认 {confirmedCount} 条</span>
            <span>💡 AI 建议 {aiSuggestedCount} 条（未确认）</span>
            <span>❓ 待澄清 {clarificationCount} 条</span>
          </div>
          <Button
            icon={<ThunderboltOutlined />}
            onClick={() => onGenerate(true)}
            loading={isGenerating}
            className={styles.generateBtn}
            size="small"
          >
            生成 User Stories（需确认假设）
          </Button>
        </div>
      )}

      {status === 'insufficient' && (
        <div className={styles.insufficientSection}>
          <div className={styles.summary}>
            <CloseCircleOutlined style={{ color: '#ff4d4f', marginRight: 6 }} />
            信息不足，无法生成 User Stories
          </div>
          {blockingReasons.length > 0 && (
            <ul className={styles.blockingList}>
              {blockingReasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
