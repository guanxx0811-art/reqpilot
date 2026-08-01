import { useState } from 'react';
import { Timeline, Tag, Button, Spin, Empty, Space } from 'antd';
import { CheckOutlined, SwapOutlined } from '@ant-design/icons';
import { useStoryVersions } from '../story-hooks';
import { STORY_LABELS } from '../story-labels';
import { StoryVersionDiff } from './StoryVersionDiff';

interface StoryVersionTimelineProps {
  storyId: string;
  adoptedVersionId: string | null;
  selectedVersionId: string | null;
  onAdopt: (versionId: string) => void;
  onSelectVersion: (versionId: string) => void;
}

export function StoryVersionTimeline({
  storyId,
  adoptedVersionId,
  selectedVersionId,
  onAdopt,
  onSelectVersion,
}: StoryVersionTimelineProps) {
  const { data: versions, isLoading } = useStoryVersions(storyId);
  const [diffOpen, setDiffOpen] = useState(false);
  const [diffVersions, setDiffVersions] = useState<{
    leftId: string;
    rightId: string;
    leftLabel: string;
    rightLabel: string;
  } | null>(null);

  if (isLoading) {
    return (
      <div style={{ textAlign: 'center', padding: 20 }}>
        <Spin size="small" />
      </div>
    );
  }

  if (!versions || versions.length === 0) {
    return <Empty description="暂无版本记录" />;
  }

  const sorted = [...versions].sort((a, b) => b.versionNumber - a.versionNumber);

  return (
    <>
      <Timeline
        items={sorted.map((v) => {
          const isAdopted = v.id === adoptedVersionId;
          const isSelected = v.id === selectedVersionId;
          return {
            color: isAdopted ? 'green' : isSelected ? 'blue' : 'gray',
            children: (
              <div
                onClick={() => onSelectVersion(v.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') onSelectVersion(v.id);
                }}
                aria-label={`查看版本 v${v.versionNumber}`}
                style={{
                  cursor: 'pointer',
                  padding: 8,
                  margin: -8,
                  borderRadius: 6,
                  background: isSelected ? 'var(--rp-accent-light, #e6f4ff)' : 'transparent',
                  border: isSelected ? '1px solid var(--rp-accent, #1677ff)' : '1px solid transparent',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                  <strong>v{v.versionNumber}</strong>
                  <Tag style={{ fontSize: 11 }}>
                    {STORY_LABELS.changeSource[v.changeSource]}
                  </Tag>
                  {isAdopted && (
                    <Tag color="green" style={{ fontSize: 11 }}>
                      当前采用
                    </Tag>
                  )}
                  {isSelected && !isAdopted && (
                    <Tag color="blue" style={{ fontSize: 11 }}>
                      正在查看
                    </Tag>
                  )}
                </div>
                <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginBottom: 4 }}>
                  {new Date(v.createdAt).toLocaleString('zh-CN')}
                </div>
                {v.changeReason && (
                  <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginBottom: 4 }}>
                    {v.changeReason}
                  </div>
                )}
                <Space size={4}>
                  {!isAdopted && (
                    <Button
                      size="small"
                      icon={<CheckOutlined />}
                      onClick={(e) => {
                        e.stopPropagation();
                        onAdopt(v.id);
                      }}
                      aria-label={`采用版本 v${v.versionNumber}`}
                    >
                      采用此版本
                    </Button>
                  )}
                  {!isAdopted && adoptedVersionId && (
                    <Button
                      size="small"
                      icon={<SwapOutlined />}
                      onClick={(e) => {
                        e.stopPropagation();
                        setDiffVersions({
                          leftId: adoptedVersionId,
                          rightId: v.id,
                          leftLabel: `v${sorted.find((x) => x.id === adoptedVersionId)?.versionNumber} (当前采用)`,
                          rightLabel: `v${v.versionNumber}`,
                        });
                        setDiffOpen(true);
                      }}
                      aria-label={`比较 v${v.versionNumber} 与当前版本`}
                    >
                      与当前版本比较
                    </Button>
                  )}
                </Space>
              </div>
            ),
          };
        })}
      />
      {diffVersions && (
        <StoryVersionDiff
          storyId={storyId}
          leftVersionId={diffVersions.leftId}
          rightVersionId={diffVersions.rightId}
          leftLabel={diffVersions.leftLabel}
          rightLabel={diffVersions.rightLabel}
          open={diffOpen}
          onClose={() => setDiffOpen(false)}
        />
      )}
    </>
  );
}
