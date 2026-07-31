import { useState } from 'react';
import { Tag, Tabs, Spin, Button, Empty, Space } from 'antd';
import { CheckOutlined, DeleteOutlined, WarningOutlined, EditOutlined } from '@ant-design/icons';
import { useStory, useStoryVersions, useConfirmStory, useDiscardStory, useAdoptStoryVersion } from '../story-hooks';
import { STORY_LABELS } from '../story-labels';
import { StoryApiError } from '../api/story-errors';
import { StorySourceRefs } from './StorySourceRefs';
import { StoryVersionTimeline } from './StoryVersionTimeline';
import { StoryEditDrawer } from './StoryEditDrawer';
import { AssistantStatusBanner } from './AssistantStatusBanner';

interface StoryDetailPanelProps {
  storyId: string;
}

export function StoryDetailPanel({ storyId }: StoryDetailPanelProps) {
  const { data: story, isLoading: storyLoading } = useStory(storyId);
  const { data: versions } = useStoryVersions(storyId);
  const confirmMutation = useConfirmStory();
  const discardMutation = useDiscardStory();
  const adoptMutation = useAdoptStoryVersion();

  const [conflictMsg, setConflictMsg] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState('content');
  const [editOpen, setEditOpen] = useState(false);

  if (storyLoading) {
    return (
      <div style={{ padding: 40, textAlign: 'center' }}>
        <Spin size="small" />
      </div>
    );
  }

  if (!story) {
    return (
      <div style={{ padding: 40 }}>
        <Empty description="Story 不存在" />
      </div>
    );
  }

  const isDiscarded = story.status === 'discarded';
  const isConfirmed = story.status === 'confirmed';
  const currentVersion = versions?.find((v) => v.isAdopted);
  const hasAdopted = !!story.adoptedVersionId;

  const handleConfirm = async () => {
    try {
      await confirmMutation.mutateAsync({ storyId, expectedRowVersion: story.rowVersion });
      setConflictMsg(null);
    } catch (e) {
      if (e instanceof StoryApiError && e.code === 'STORY_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
      }
    }
  };

  const handleDiscard = () => {
    discardMutation.mutate(
      { storyId, expectedRowVersion: story.rowVersion },
      {
        onError: (e) => {
          if (e instanceof StoryApiError && e.code === 'STORY_ROW_VERSION_CONFLICT') {
            setConflictMsg(e.message);
          }
        },
      },
    );
  };

  const handleAdopt = async (versionId: string) => {
    try {
      await adoptMutation.mutateAsync({ storyId, versionId, expectedRowVersion: story.rowVersion });
      setConflictMsg(null);
    } catch (e) {
      if (e instanceof StoryApiError) {
        if (e.code === 'STORY_ROW_VERSION_CONFLICT') setConflictMsg(e.message);
        // ALREADY_ADOPTED — silently ignore
      }
    }
  };

  const tabItems = [
    {
      key: 'content',
      label: '内容',
      children: (
        <div style={{ padding: 16 }}>
          {conflictMsg && <AssistantStatusBanner type="conflict" message={conflictMsg} />}
          <div style={{ marginBottom: 12 }}>
            <Tag color={isDiscarded ? 'default' : isConfirmed ? 'green' : 'purple'}>
              {STORY_LABELS.storyStatus[story.status]}
            </Tag>
            {story.adoptedVersionNumber && (
              <Tag>采用版本 v{story.adoptedVersionNumber}</Tag>
            )}
            {story.containsAssumptions && (
              <Tag color="orange" icon={<WarningOutlined />}>包含假设</Tag>
            )}
          </div>
          <h3 style={{ margin: '0 0 16px', fontSize: 18 }}>{story.title}</h3>
          {currentVersion && (
            <>
              {currentVersion.userRole && <Field label="用户角色" value={currentVersion.userRole} />}
              {currentVersion.goal && <Field label="目标" value={currentVersion.goal} />}
              {currentVersion.businessValue && <Field label="业务价值" value={currentVersion.businessValue} />}
              {currentVersion.description && <Field label="描述" value={currentVersion.description} />}
              {currentVersion.priority && <Field label="优先级" value={currentVersion.priority} />}
              {currentVersion.acceptanceCriteria.length > 0 && (
                <ListField label="验收标准" items={currentVersion.acceptanceCriteria} />
              )}
              {currentVersion.businessRules.length > 0 && (
                <ListField label="业务规则" items={currentVersion.businessRules} />
              )}
              {currentVersion.assumptions.length > 0 && (
                <ListField label="假设" items={currentVersion.assumptions} warning />
              )}
              {currentVersion.dependencies.length > 0 && (
                <ListField label="依赖" items={currentVersion.dependencies} />
              )}
              {currentVersion.risks.length > 0 && (
                <ListField label="风险" items={currentVersion.risks} />
              )}
            </>
          )}
          {!isDiscarded && (
            <Space style={{ marginTop: 16 }} wrap>
              <Button icon={<EditOutlined />} onClick={() => setEditOpen(true)}>
                编辑并创建新版本
              </Button>
              {!isConfirmed && hasAdopted && (
                <Button icon={<CheckOutlined />} onClick={handleConfirm} loading={confirmMutation.isPending}>
                  确认 Story
                </Button>
              )}
              <Button danger icon={<DeleteOutlined />} onClick={handleDiscard} loading={discardMutation.isPending}>
                废弃 Story
              </Button>
            </Space>
          )}
        </div>
      ),
    },
    {
      key: 'versions',
      label: `版本 (${versions?.length ?? 0})`,
      children: (
        <div style={{ padding: 16 }}>
          <StoryVersionTimeline
            storyId={storyId}
            adoptedVersionId={story.adoptedVersionId}
            onAdopt={handleAdopt}
          />
        </div>
      ),
    },
    {
      key: 'sources',
      label: '来源',
      children: (
        <div style={{ padding: 16 }}>
          <StorySourceRefs storyId={storyId} />
        </div>
      ),
    },
  ];

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div
        style={{
          padding: '12px 16px',
          fontWeight: 600,
          fontSize: 14,
          color: 'var(--rp-title)',
          borderBottom: '1px solid var(--rp-normal-border)',
        }}
      >
        Story 详情
      </div>
      <div style={{ flex: 1, overflow: 'auto' }}>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          size="small"
          tabBarStyle={{ padding: '0 16px', marginBottom: 0 }}
          items={tabItems}
        />
      </div>
      <StoryEditDrawer
        open={editOpen}
        storyId={storyId}
        storyTitle={story.title}
        storyRowVersion={story.rowVersion}
        onClose={() => setEditOpen(false)}
      />
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--rp-text, #333)', whiteSpace: 'pre-wrap' }}>{value}</div>
    </div>
  );
}

function ListField({ label, items, warning }: { label: string; items: string[]; warning?: boolean }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginBottom: 4 }}>
        {warning && <WarningOutlined style={{ color: '#faad14', marginRight: 4 }} />}
        {label} ({items.length})
      </div>
      <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13, color: 'var(--rp-text, #333)' }}>
        {items.map((item, i) => (
          <li key={i} style={{ marginBottom: 2 }}>
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}
