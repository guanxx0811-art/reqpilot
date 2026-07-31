import { useState } from 'react';
import { Drawer, Tag, Spin, Empty } from 'antd';
import { SwapOutlined } from '@ant-design/icons';
import { useStoryApi } from '../story-context';
import { STORY_LABELS } from '../story-labels';
import type { UserStoryFieldDiffView } from '../story-schemas';

interface StoryVersionDiffProps {
  storyId: string;
  leftVersionId: string;
  rightVersionId: string;
  leftLabel: string;
  rightLabel: string;
  open: boolean;
  onClose: () => void;
}

export function StoryVersionDiff({
  storyId,
  leftVersionId,
  rightVersionId,
  leftLabel,
  rightLabel,
  open,
  onClose,
}: StoryVersionDiffProps) {
  const api = useStoryApi();
  const [diffs, setDiffs] = useState<UserStoryFieldDiffView[]>([]);
  const [loading, setLoading] = useState(false);

  const handleOpen = async () => {
    setLoading(true);
    try {
      const result = await api.compareStoryVersions(storyId, leftVersionId, rightVersionId);
      setDiffs(result);
    } catch {
      setDiffs([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Drawer
      title={
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <SwapOutlined />
          版本对比
        </div>
      }
      open={open}
      onClose={onClose}
      width={700}
      afterOpenChange={(visible) => {
        if (visible) handleOpen();
      }}
    >
      {loading && (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <Spin size="small" />
        </div>
      )}
      {!loading && diffs.length === 0 && (
        <Empty description="两个版本内容相同" />
      )}
      {!loading && diffs.length > 0 && (
        <div>
          <div
            style={{
              display: 'flex',
              marginBottom: 16,
              padding: '8px 12px',
              background: 'var(--rp-page-bg)',
              borderRadius: 6,
              fontSize: 13,
            }}
          >
            <div style={{ flex: 1 }}>
              <Tag color="blue">{leftLabel}</Tag>
            </div>
            <div style={{ flex: 1, textAlign: 'right' }}>
              <Tag color="purple">{rightLabel}</Tag>
            </div>
          </div>
          {diffs.map((d, i) => (
            <div
              key={i}
              style={{
                padding: '10px 0',
                borderBottom: '1px solid var(--rp-normal-border)',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  marginBottom: 4,
                }}
              >
                <strong style={{ fontSize: 13 }}>{d.fieldName}</strong>
                <Tag
                  color={
                    d.changeType === 'added'
                      ? 'green'
                      : d.changeType === 'removed'
                        ? 'red'
                        : 'blue'
                  }
                >
                  {STORY_LABELS.changeType[d.changeType]}
                </Tag>
                {d.leftIsAdopted && <Tag color="green">当前采用</Tag>}
              </div>
              <div style={{ display: 'flex', gap: 16, fontSize: 12 }}>
                <div
                  style={{
                    flex: 1,
                    padding: 8,
                    background: d.changeType === 'removed' ? '#fff2f0' : '#f6ffed',
                    borderRadius: 4,
                    whiteSpace: 'pre-wrap',
                    color: d.leftValue ? 'var(--rp-text)' : 'var(--rp-secondary)',
                  }}
                >
                  {d.leftValue || '(空)'}
                </div>
                <div
                  style={{
                    flex: 1,
                    padding: 8,
                    background: d.changeType === 'added' ? '#f6ffed' : '#fff2f0',
                    borderRadius: 4,
                    whiteSpace: 'pre-wrap',
                    color: d.rightValue ? 'var(--rp-text)' : 'var(--rp-secondary)',
                  }}
                >
                  {d.rightValue || '(空)'}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </Drawer>
  );
}
