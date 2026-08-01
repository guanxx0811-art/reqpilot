import { Button, Checkbox, Alert, Tag, Tooltip } from 'antd';
import { WarningOutlined } from '@ant-design/icons';
import type { UserStorySummaryView } from '@/features/ai-assistant/story-schemas';
import { STORY_LABELS } from '@/features/ai-assistant/story-labels';
import type { GroupingErrorCode } from '../grouping-schemas';
import { getGroupingErrorMessage } from '../grouping-schemas';

interface StorySelectionStepProps {
  stories: UserStorySummaryView[];
  selectedIds: string[];
  onSelectionChange: (ids: string[]) => void;
  isTemporarySession: boolean;
  onPreview: () => void;
  onCancel: () => void;
  isLoading: boolean;
  error: { code: GroupingErrorCode | 'NOT_PROJECT'; message: string } | null;
}

interface StoryEligibility {
  eligible: boolean;
  reason: string | null;
}

function checkEligibility(story: UserStorySummaryView): StoryEligibility {
  if (story.status === 'discarded') {
    return { eligible: false, reason: 'Story 已废弃' };
  }
  if (story.status === 'draft') {
    return { eligible: false, reason: 'Story 尚未确认' };
  }
  if (story.status === 'confirmed') {
    // Need to check adoptedVersionId — from the summary view we have
    // adoptedVersionNumber but not adoptedVersionId.
    // However, the listStories API enriches with adopted version info.
    // We check adoptedVersionNumber as the heuristic: if null, no adopted version.
    if (story.adoptedVersionNumber === null) {
      return { eligible: false, reason: 'Story 尚未采用版本' };
    }
    return { eligible: true, reason: null };
  }
  return { eligible: false, reason: 'Story 状态异常' };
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

export function StorySelectionStep({
  stories,
  selectedIds,
  onSelectionChange,
  isTemporarySession,
  onPreview,
  onCancel,
  isLoading,
  error,
}: StorySelectionStepProps) {
  const handleToggle = (storyId: string) => {
    if (isTemporarySession) return;
    const story = stories.find((s) => s.id === storyId);
    if (!story) return;
    const { eligible } = checkEligibility(story);
    if (!eligible) return;

    if (selectedIds.includes(storyId)) {
      onSelectionChange(selectedIds.filter((id) => id !== storyId));
    } else {
      onSelectionChange([...selectedIds, storyId]);
    }
  };

  const handleToggleAll = () => {
    const eligibleIds = stories
      .filter((s) => checkEligibility(s).eligible)
      .map((s) => s.id);
    if (eligibleIds.length === 0) return;

    const allSelected = eligibleIds.every((id) => selectedIds.includes(id));
    if (allSelected) {
      onSelectionChange(selectedIds.filter((id) => !eligibleIds.includes(id)));
    } else {
      const newSet = new Set([...selectedIds, ...eligibleIds]);
      onSelectionChange(Array.from(newSet));
    }
  };

  const eligibleCount = stories.filter((s) => checkEligibility(s).eligible).length;
  const allEligibleSelected =
    eligibleCount > 0 &&
    stories
      .filter((s) => checkEligibility(s).eligible)
      .every((s) => selectedIds.includes(s.id));

  const hasSelected = selectedIds.length > 0;

  return (
    <div>
      {/* Temporary session error */}
      {isTemporarySession && (
        <Alert
          type="warning"
          showIcon
          message="当前为临时会话，需先转为项目会话才能创建 WorkOrder"
          style={{ marginBottom: 16 }}
        />
      )}

      {/* API error */}
      {error && error.code === 'TEMPORARY_SESSION' && (
        <Alert
          type="error"
          showIcon
          message={getGroupingErrorMessage('TEMPORARY_SESSION')}
          style={{ marginBottom: 16 }}
        />
      )}

      {error && error.code === 'INELIGIBLE_STORIES' && (
        <Alert
          type="warning"
          showIcon
          message={error.message}
          style={{ marginBottom: 16 }}
        />
      )}

      {error && error.code === 'NETWORK_ERROR' && (
        <Alert
          type="error"
          showIcon
          message={error.message}
          style={{ marginBottom: 16 }}
          action={
            <Button size="small" onClick={onPreview} loading={isLoading}>
              重试
            </Button>
          }
        />
      )}

      {/* Select all */}
      {!isTemporarySession && stories.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <Checkbox
            checked={allEligibleSelected}
            indeterminate={hasSelected && !allEligibleSelected}
            onChange={handleToggleAll}
            disabled={eligibleCount === 0}
          >
            全选（{eligibleCount} 条可选）
          </Checkbox>
        </div>
      )}

      {/* Story list */}
      <div
        style={{
          maxHeight: 360,
          overflow: 'auto',
          border: '1px solid var(--rp-normal-border, #e8e8e8)',
          borderRadius: 6,
        }}
      >
        {stories.length === 0 && (
          <div style={{ padding: 24, textAlign: 'center', color: 'var(--rp-secondary)' }}>
            当前会话暂无 Story
          </div>
        )}
        {stories.map((s) => {
          const { eligible, reason } = checkEligibility(s);
          const isSelected = selectedIds.includes(s.id);

          const checkbox = (
            <Checkbox
              checked={isSelected}
              disabled={isTemporarySession || !eligible}
              onChange={() => handleToggle(s.id)}
            />
          );

          return (
            <div
              key={s.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                padding: '10px 16px',
                borderBottom: '1px solid var(--rp-normal-border, #e8e8e8)',
                opacity: eligible ? 1 : 0.55,
                cursor: isTemporarySession || !eligible ? 'not-allowed' : 'pointer',
              }}
              onClick={() => handleToggle(s.id)}
            >
              <div style={{ flexShrink: 0, marginRight: 10 }}>
                {eligible ? (
                  checkbox
                ) : (
                  <Tooltip title={reason}>
                    {checkbox}
                  </Tooltip>
                )}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ fontWeight: 500, fontSize: 12, color: 'var(--rp-secondary)' }}>
                    #{s.storyNumber}
                  </span>
                  <span
                    style={{
                      fontWeight: 500,
                      fontSize: 13,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {s.title}
                  </span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 4, fontSize: 11 }}>
                  <Tag
                    color={statusColor(s.status)}
                    style={{ fontSize: 11, lineHeight: '16px', padding: '0 6px' }}
                  >
                    {STORY_LABELS.storyStatus[s.status]}
                  </Tag>
                  {s.adoptedVersionNumber && (
                    <span style={{ color: 'var(--rp-secondary)' }}>v{s.adoptedVersionNumber}</span>
                  )}
                  {s.containsAssumptions && (
                    <WarningOutlined style={{ color: '#faad14', fontSize: 12 }} title="包含假设" />
                  )}
                  {!eligible && reason && (
                    <span style={{ color: 'var(--rp-error, #ff4d4f)', fontSize: 11 }}>
                      {reason}
                    </span>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Footer */}
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
        <Button onClick={onCancel}>取消</Button>
        <Button
          type="primary"
          onClick={onPreview}
          loading={isLoading}
          disabled={isTemporarySession || !hasSelected}
        >
          预览分组
        </Button>
      </div>
    </div>
  );
}
