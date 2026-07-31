import { Timeline, Tag, Button, Spin, Empty } from 'antd';
import { CheckOutlined } from '@ant-design/icons';
import { useStoryVersions } from '../story-hooks';
import { STORY_LABELS } from '../story-labels';

interface StoryVersionTimelineProps {
  storyId: string;
  adoptedVersionId: string | null;
  onAdopt: (versionId: string) => void;
}

export function StoryVersionTimeline({
  storyId,
  adoptedVersionId,
  onAdopt,
}: StoryVersionTimelineProps) {
  const { data: versions, isLoading } = useStoryVersions(storyId);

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
    <Timeline
      items={sorted.map((v) => {
        const isAdopted = v.id === adoptedVersionId;
        return {
          color: isAdopted ? 'green' : 'gray',
          children: (
            <div>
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
              </div>
              <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginBottom: 4 }}>
                {new Date(v.createdAt).toLocaleString('zh-CN')}
              </div>
              {v.changeReason && (
                <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginBottom: 4 }}>
                  {v.changeReason}
                </div>
              )}
              {!isAdopted && (
                <Button
                  size="small"
                  icon={<CheckOutlined />}
                  onClick={() => onAdopt(v.id)}
                  aria-label={`采用版本 v${v.versionNumber}`}
                >
                  采用此版本
                </Button>
              )}
            </div>
          ),
        };
      })}
    />
  );
}
