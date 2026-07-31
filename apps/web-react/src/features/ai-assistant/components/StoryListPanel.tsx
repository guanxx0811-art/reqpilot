import { Tag } from 'antd';
import { WarningOutlined } from '@ant-design/icons';
import type { UserStorySummaryView } from '../story-schemas';
import { STORY_LABELS } from '../story-labels';

interface StoryListPanelProps {
  stories: UserStorySummaryView[];
  selectedStoryId: string | undefined;
  onSelect: (storyId: string) => void;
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

export function StoryListPanel({ stories, selectedStoryId, onSelect }: StoryListPanelProps) {
  return (
    <div style={{ height: '100%', overflow: 'auto' }}>
      <div
        style={{
          padding: '12px 16px',
          fontWeight: 600,
          fontSize: 14,
          color: 'var(--rp-title)',
          borderBottom: '1px solid var(--rp-normal-border)',
        }}
      >
        Story 列表 ({stories.length})
      </div>
      {stories.map((s) => {
        const isSelected = s.id === selectedStoryId;
        return (
          <div
            key={s.id}
            onClick={() => onSelect(s.id)}
            role="option"
            aria-selected={isSelected}
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onSelect(s.id);
            }}
            style={{
              padding: '10px 16px',
              cursor: 'pointer',
              borderBottom: '1px solid var(--rp-normal-border)',
              background: isSelected ? 'var(--rp-white, #fff)' : 'transparent',
              borderLeft: isSelected ? '3px solid var(--rp-purple, #7f56d9)' : '3px solid transparent',
              transition: 'background 0.15s',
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
            </div>
          </div>
        );
      })}
    </div>
  );
}
