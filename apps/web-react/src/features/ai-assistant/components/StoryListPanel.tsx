import { useState, useCallback } from 'react';
import { Tag, Button, Checkbox, Tooltip } from 'antd';
import { WarningOutlined, ThunderboltOutlined } from '@ant-design/icons';
import type { UserStorySummaryView } from '../story-schemas';
import { STORY_LABELS } from '../story-labels';
import { CreateFromStoriesModal } from '@/features/work-orders/components/CreateFromStoriesModal';

interface StoryListPanelProps {
  stories: UserStorySummaryView[];
  selectedStoryId: string | undefined;
  onSelect: (storyId: string) => void;
  sessionId: string;
  isTemporarySession: boolean;
  workOrderSelectedIds: string[];
  onWorkOrderSelectionChange: (ids: string[]) => void;
}

interface StoryEligibility {
  eligible: boolean;
  reason: string | null;
}

function checkEligibility(story: UserStorySummaryView): StoryEligibility {
  if (story.status === 'discarded') {
    return { eligible: false, reason: '已废弃' };
  }
  if (story.status === 'draft') {
    return { eligible: false, reason: '尚未确认' };
  }
  if (story.status === 'confirmed') {
    if (story.adoptedVersionNumber === null) {
      return { eligible: false, reason: '未采用版本' };
    }
    return { eligible: true, reason: null };
  }
  return { eligible: false, reason: '状态异常' };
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

export function StoryListPanel({
  stories,
  selectedStoryId,
  onSelect,
  sessionId,
  isTemporarySession,
  workOrderSelectedIds,
  onWorkOrderSelectionChange,
}: StoryListPanelProps) {
  const [modalOpen, setModalOpen] = useState(false);

  const handleWOToggle = useCallback(
    (storyId: string) => {
      const story = stories.find((s) => s.id === storyId);
      if (!story || !checkEligibility(story).eligible) return;

      if (workOrderSelectedIds.includes(storyId)) {
        onWorkOrderSelectionChange(workOrderSelectedIds.filter((id) => id !== storyId));
      } else {
        onWorkOrderSelectionChange([...workOrderSelectedIds, storyId]);
      }
    },
    [stories, workOrderSelectedIds, onWorkOrderSelectionChange],
  );

  const handleRowClick = useCallback(
    (storyId: string) => {
      // Click row body → view detail
      onSelect(storyId);
    },
    [onSelect],
  );

  const eligibleCount = stories.filter((s) => checkEligibility(s).eligible).length;

  return (
    <div style={{ height: '100%', overflow: 'auto' }}>
      <div
        style={{
          padding: '12px 16px',
          fontWeight: 600,
          fontSize: 14,
          color: 'var(--rp-title)',
          borderBottom: '1px solid var(--rp-normal-border)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <span>Story 列表 ({stories.length})</span>
        <Tooltip
          title={
            isTemporarySession
              ? '临时会话不支持创建 WorkOrder'
              : eligibleCount < 2
                ? `至少需要 2 条符合条件的 Story（当前有 ${eligibleCount} 条）`
                : workOrderSelectedIds.length < 2
                  ? `请选择至少 2 条 Story（已选 ${workOrderSelectedIds.length} 条）`
                  : undefined
          }
        >
          {/* Tooltip 需要可触发子元素；disabled button 本身不响应鼠标，用 span 包裹 */}
          <span>
            <Button
              type="primary"
              size="small"
              icon={<ThunderboltOutlined />}
              disabled={isTemporarySession || workOrderSelectedIds.length < 2}
              onClick={() => setModalOpen(true)}
            >
              生成 WorkOrder
            </Button>
          </span>
        </Tooltip>
      </div>
      {stories.map((s) => {
        const isSelected = s.id === selectedStoryId;
        const { eligible, reason } = checkEligibility(s);
        const isWOChecked = workOrderSelectedIds.includes(s.id);

        return (
          <div
            key={s.id}
            role="option"
            aria-selected={isSelected}
            style={{
              display: 'flex',
              alignItems: 'center',
              padding: '10px 16px',
              cursor: 'pointer',
              borderBottom: '1px solid var(--rp-normal-border)',
              background: isSelected ? 'var(--rp-white, #fff)' : 'transparent',
              borderLeft: isSelected ? '3px solid var(--rp-purple, #7f56d9)' : '3px solid transparent',
              transition: 'background 0.15s',
              opacity: eligible ? 1 : 0.55,
            }}
          >
            {/* Checkbox column — always rendered, disabled for ineligible */}
            <div
              style={{ flexShrink: 0, marginRight: 10 }}
              onClick={(e) => e.stopPropagation()}
            >
              {eligible ? (
                <Checkbox
                  checked={isWOChecked}
                  onChange={() => handleWOToggle(s.id)}
                />
              ) : (
                <Tooltip title={reason}>
                  <Checkbox
                    checked={false}
                    disabled
                  />
                </Tooltip>
              )}
            </div>

            {/* Story body — click goes to detail */}
            <div
              style={{ flex: 1, minWidth: 0 }}
              onClick={() => handleRowClick(s.id)}
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter') handleRowClick(s.id);
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                <span style={{ fontWeight: 500, fontSize: 12, color: 'var(--rp-secondary)' }}>
                  #{s.storyNumber}
                </span>
                <span
                  style={{
                    fontWeight: 500,
                    fontSize: 13,
                    color: 'var(--rp-title)',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                    flex: 1,
                  }}
                >
                  {s.title}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11 }}>
                <Tag color={statusColor(s.status)} style={{ fontSize: 11, lineHeight: '16px', padding: '0 6px' }}>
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
      <CreateFromStoriesModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        sessionId={sessionId}
        isTemporarySession={isTemporarySession}
        defaultSelectedIds={workOrderSelectedIds}
      />
    </div>
  );
}
