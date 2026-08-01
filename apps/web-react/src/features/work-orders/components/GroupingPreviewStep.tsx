import { Button, Alert, Tag, Card } from 'antd';
import { WarningOutlined, InfoCircleOutlined } from '@ant-design/icons';
import type { WorkOrderGroupingPreview } from '../grouping-schemas';
import type { GroupingErrorCode } from '../grouping-schemas';
import { STORY_LABELS } from '@/features/ai-assistant/story-labels';

interface GroupingPreviewStepProps {
  previewData: WorkOrderGroupingPreview;
  isCreating: boolean;
  onConfirm: () => void;
  onBack: () => void;
  error: { code: GroupingErrorCode | 'NOT_PROJECT'; message: string } | null;
}

function statusColor(status: string): string {
  switch (status) {
    case 'confirmed':
      return 'green';
    case 'discarded':
      return 'default';
    default:
      return 'purple';
  }
}

export function GroupingPreviewStep({
  previewData,
  isCreating,
  onConfirm,
  onBack,
  error,
}: GroupingPreviewStepProps) {
  const groupCount = previewData.groups.length;

  return (
    <div>
      {/* Snapshot info tip */}
      <Alert
        type="info"
        showIcon
        icon={<InfoCircleOutlined />}
        message="创建 WorkOrder 时将记录当前 Story 版本的不可变快照，后续 Story 修改不影响已创建的 WorkOrder。"
        style={{ marginBottom: 16 }}
      />

      {/* Error */}
      {error && (
        <Alert
          type="error"
          showIcon
          message={error.message}
          style={{ marginBottom: 16 }}
        />
      )}

      {/* Warnings from backend */}
      {previewData.warnings.length > 0 && (
        <Alert
          type="warning"
          showIcon
          message={
            <ul style={{ margin: 0, paddingLeft: 16 }}>
              {previewData.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          }
          style={{ marginBottom: 16 }}
        />
      )}

      {/* Groups */}
      <div style={{ maxHeight: 400, overflow: 'auto' }}>
        {previewData.groups.map((group) => (
          <Card
            key={group.groupKey}
            size="small"
            title={
              <span style={{ fontWeight: 500, fontSize: 14 }}>
                {group.suggestedTitle}
              </span>
            }
            style={{ marginBottom: 12 }}
          >
            {/* Source Story */}
            {group.storySummaries.map((summary) => (
              <div
                key={summary.storyId}
                style={{
                  marginBottom: 12,
                  padding: '8px 12px',
                  background: 'var(--rp-bg-light, #fafafa)',
                  borderRadius: 6,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                  <span style={{ fontWeight: 500, fontSize: 12, color: 'var(--rp-secondary)' }}>
                    #{summary.storyNumber}
                  </span>
                  <span style={{ fontWeight: 500, fontSize: 13 }}>
                    {summary.title}
                  </span>
                  <Tag
                    color={statusColor(summary.status)}
                    style={{ fontSize: 11, lineHeight: '16px', padding: '0 6px' }}
                  >
                    {STORY_LABELS.storyStatus[summary.status as keyof typeof STORY_LABELS.storyStatus] ?? summary.status}
                  </Tag>
                  <span style={{ fontSize: 11, color: 'var(--rp-secondary)' }}>
                    v{summary.versionNumber}
                  </span>
                </div>
                {summary.containsAssumptions && (
                  <div style={{ fontSize: 11, color: '#faad14' }}>
                    <WarningOutlined style={{ marginRight: 4 }} />
                    包含假设
                  </div>
                )}
              </div>
            ))}

            {/* Acceptance criteria preview */}
            {group.acceptanceCriteriaPreview.length > 0 && (
              <div style={{ marginBottom: 8 }}>
                <div style={{ fontSize: 12, fontWeight: 500, color: 'var(--rp-secondary)', marginBottom: 4 }}>
                  验收标准预览
                </div>
                <ul style={{ margin: 0, paddingLeft: 20, fontSize: 12 }}>
                  {group.acceptanceCriteriaPreview.map((ac, i) => (
                    <li key={i} style={{ marginBottom: 2 }}>{ac}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Assumptions warning */}
            {group.assumptionsWarning && (
              <Alert
                type="warning"
                showIcon
                message="此 Story 包含未确认的假设，将作为 WorkOrder 输入带入"
                style={{ fontSize: 12 }}
              />
            )}
          </Card>
        ))}
      </div>

      {/* Summary count */}
      <div
        style={{
          marginTop: 12,
          padding: '8px 0',
          color: 'var(--rp-secondary)',
          fontSize: 13,
        }}
      >
        共 {groupCount} 个 WorkOrder 待创建
      </div>

      {/* Footer */}
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 8 }}>
        <Button onClick={onBack} disabled={isCreating}>
          返回选择
        </Button>
        <Button
          type="primary"
          onClick={onConfirm}
          loading={isCreating}
          disabled={isCreating}
        >
          确认创建（{groupCount}）
        </Button>
      </div>
    </div>
  );
}
