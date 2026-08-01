import { useState, useEffect, useRef } from 'react';
import { Tag, Tabs, Spin, Button, Empty, Space, Modal, message, Tooltip } from 'antd';
import {
  CheckOutlined,
  DeleteOutlined,
  WarningOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  RobotOutlined,
} from '@ant-design/icons';
import {
  useStory,
  useStoryVersions,
  useConfirmStory,
  useDiscardStory,
  useAdoptStoryVersion,
} from '../story-hooks';
import { STORY_LABELS } from '../story-labels';
import { StoryApiError } from '../api/story-errors';
import { StorySourceRefs } from './StorySourceRefs';
import { StoryVersionTimeline } from './StoryVersionTimeline';
import { StoryEditDrawer } from './StoryEditDrawer';
import { StoryRefineModal } from './StoryRefineModal';
import { StoryVersionDiff } from './StoryVersionDiff';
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

  // ── AI Refinement Modal ──
  const [refineModalOpen, setRefineModalOpen] = useState(false);
  const [refineBaseVersionId, setRefineBaseVersionId] = useState<string>('');
  const [refineBaseVersionNumber, setRefineBaseVersionNumber] = useState<number>(0);

  // ── Refinement Diff ──
  const [refineDiffOpen, setRefineDiffOpen] = useState(false);
  const [refineDiffLeftId, setRefineDiffLeftId] = useState<string>('');
  const [refineDiffRightId, setRefineDiffRightId] = useState<string>('');
  const [refineDiffLeftLabel, setRefineDiffLeftLabel] = useState<string>('');
  const [refineDiffRightLabel, setRefineDiffRightLabel] = useState<string>('');

  // ── Version selection —— 用于内容展示和 AI 优化 ──
  // hooks 必须在 early return 之前，确保 render 调用顺序一致。
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);

  // pendingSelectedVersionId 桥接 refine 成功与版本列表 refetch 之间的时间窗口：
  // refine 返回 v2 时立即写入 selectedVersionId，但 versions 可能还只有 [v1]；
  // 如果 useEffect 因 prev 不在列表中而重置为 versions[0]，v2 会丢失。
  // 使用 ref 记住目标，等 refetch 完成后确认。
  const pendingSelectedVersionId = useRef<string | null>(null);

  useEffect(() => {
    if (!versions || versions.length === 0) {
      setSelectedVersionId(null);
      return;
    }
    // 如果 pending 版本已出现在列表中 → 确认选择并清除 pending
    if (
      pendingSelectedVersionId.current &&
      versions.some((v) => v.id === pendingSelectedVersionId.current)
    ) {
      setSelectedVersionId(pendingSelectedVersionId.current);
      pendingSelectedVersionId.current = null;
      return;
    }
    setSelectedVersionId((prev) => {
      // 用户已有选择且版本仍在列表中 → 保留
      if (prev && versions.some((v) => v.id === prev)) return prev;
      // 有 pending 但版本尚未出现 → 保留 pending（可能是 stale versions 数据）
      if (pendingSelectedVersionId.current) return pendingSelectedVersionId.current;
      // 无选择 → 默认最新版本
      return versions[0].id;
    });
  }, [versions]);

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

  // 当前展示版本：由用户选中的 selectedVersionId 决定。
  const currentVersion = selectedVersionId
    ? (versions?.find((v) => v.id === selectedVersionId) ?? null)
    : null;

  const handleSelectVersion = (versionId: string) => {
    setSelectedVersionId(versionId);
    setActiveTab('versions');
  };

  const hasAdopted = !!story.adoptedVersionId;

  const handleConfirm = async () => {
    try {
      await confirmMutation.mutateAsync({
        storyId,
        expectedRowVersion: story.rowVersion,
      });
      setConflictMsg(null);
      message.success('Story 已确认');
    } catch (e) {
      if (e instanceof StoryApiError && e.code === 'STORY_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
      } else {
        message.error(e instanceof Error ? e.message : '确认失败');
      }
    }
  };

  const handleDiscard = () => {
    Modal.confirm({
      title: '废弃 Story',
      icon: <ExclamationCircleOutlined />,
      content: '废弃后该 Story 将变为只读，确定继续吗？',
      okText: '废弃',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await discardMutation.mutateAsync({
            storyId,
            expectedRowVersion: story.rowVersion,
          });
          message.success('Story 已废弃');
          setConflictMsg(null);
        } catch (e) {
          if (e instanceof StoryApiError && e.code === 'STORY_ROW_VERSION_CONFLICT') {
            setConflictMsg(e.message);
          } else {
            message.error(e instanceof Error ? e.message : '废弃失败');
          }
        }
      },
    });
  };

  const handleAdopt = async (versionId: string) => {
    try {
      await adoptMutation.mutateAsync({
        storyId,
        versionId,
        expectedRowVersion: story.rowVersion,
      });
      setConflictMsg(null);
      message.success(`已采用版本 v${versions?.find((v) => v.id === versionId)?.versionNumber}`);
    } catch (e) {
      if (e instanceof StoryApiError) {
        if (e.code === 'STORY_ROW_VERSION_CONFLICT') {
          setConflictMsg(e.message);
        } else if (e.code !== 'ALREADY_ADOPTED') {
          message.error(e.message);
        }
      }
    }
  };

  const priorityLabel = (p: string | null) => {
    const map: Record<string, string> = { critical: '严重', high: '高', medium: '中', low: '低' };
    return p ? map[p] ?? p : null;
  };

  // ── AI Refinement eligibility ──
  // draft 和 confirmed 均允许；不要求先 Adopt；基于当前展示版本。
  const refineDisabled = isDiscarded || !currentVersion;
  const refineDisabledReason = isDiscarded
    ? '已废弃的 Story 不支持优化'
    : !currentVersion
      ? '无可优化版本'
      : undefined;

  const handleOpenRefineModal = () => {
    if (!currentVersion) return;
    setRefineBaseVersionId(currentVersion.id);
    setRefineBaseVersionNumber(currentVersion.versionNumber);
    setRefineModalOpen(true);
  };

  const handleRefineSuccess = (newVersionId: string, newVersionNumber: number) => {
    setRefineModalOpen(false);
    message.success('AI 优化完成，新版本已创建');
    // 记录 pending 目标，等版本列表 refetch 后自动确认
    pendingSelectedVersionId.current = newVersionId;
    setSelectedVersionId(newVersionId);
    // 切换到版本 Tab 并打开 Diff
    setActiveTab('versions');
    setRefineDiffLeftId(refineBaseVersionId);
    setRefineDiffRightId(newVersionId);
    setRefineDiffLeftLabel(`v${refineBaseVersionNumber} (优化前)`);
    setRefineDiffRightLabel(`v${newVersionNumber} (AI 优化)`);
    setRefineDiffOpen(true);
  };

  const tabItems = [
    {
      key: 'content',
      label: '内容',
      children: (
        <div style={{ padding: 16 }}>
          {conflictMsg && <AssistantStatusBanner type="conflict" message={conflictMsg} />}

          {/* Header info */}
          <div style={{ marginBottom: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <Tag color={isDiscarded ? 'default' : isConfirmed ? 'green' : 'purple'}>
                {STORY_LABELS.storyStatus[story.status]}
              </Tag>
              {story.adoptedVersionNumber && (
                <Tag>当前采用版本 v{story.adoptedVersionNumber}</Tag>
              )}
              {currentVersion?.priority && (
                <Tag color="blue">{priorityLabel(currentVersion.priority)}</Tag>
              )}
              {story.containsAssumptions && (
                <Tag color="orange" icon={<WarningOutlined />}>包含假设</Tag>
              )}
            </div>
            <h3 style={{ margin: '0 0 4px', fontSize: 18 }}>{story.title}</h3>
            <p style={{ margin: 0, fontSize: 12, color: 'var(--rp-secondary)' }}>
              采用版本决定当前 Story 内容；确认 Story 表示内容已准备进入后续流程。
            </p>
          </div>

          {/* Story statement */}
          {currentVersion && (currentVersion.userRole || currentVersion.goal || currentVersion.businessValue) && (
            <Section title="Story Statement">
              {currentVersion.userRole && (
                <div style={{ marginBottom: 4 }}>
                  <strong>作为</strong> {currentVersion.userRole}
                </div>
              )}
              {currentVersion.goal && (
                <div style={{ marginBottom: 4 }}>
                  <strong>我希望</strong> {currentVersion.goal}
                </div>
              )}
              {currentVersion.businessValue && (
                <div style={{ marginBottom: 4 }}>
                  <strong>以便</strong> {currentVersion.businessValue}
                </div>
              )}
            </Section>
          )}

          {currentVersion?.description && <Section title="描述" body={currentVersion.description} />}

          {currentVersion && currentVersion.acceptanceCriteria.length > 0 && (
            <Section title={`验收标准（${currentVersion.acceptanceCriteria.length}）`}>
              <ol style={{ margin: 0, paddingLeft: 20, fontSize: 13 }}>
                {currentVersion.acceptanceCriteria.map((item, i) => (
                  <li key={i} style={{ marginBottom: 2 }}>{item}</li>
                ))}
              </ol>
            </Section>
          )}

          {currentVersion && currentVersion.businessRules.length > 0 && (
            <Section title={`业务规则（${currentVersion.businessRules.length}）`}>
              <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13 }}>
                {currentVersion.businessRules.map((item, i) => (
                  <li key={i} style={{ marginBottom: 2 }}>{item}</li>
                ))}
              </ul>
            </Section>
          )}

          {currentVersion && currentVersion.assumptions.length > 0 && (
            <Section title={`假设（${currentVersion.assumptions.length}）`} warning>
              <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13 }}>
                {currentVersion.assumptions.map((item, i) => (
                  <li key={i} style={{ marginBottom: 2 }}>{item}</li>
                ))}
              </ul>
            </Section>
          )}

          {currentVersion && currentVersion.dependencies.length > 0 && (
            <Section title={`依赖（${currentVersion.dependencies.length}）`}>
              <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13 }}>
                {currentVersion.dependencies.map((item, i) => (
                  <li key={i} style={{ marginBottom: 2 }}>{item}</li>
                ))}
              </ul>
            </Section>
          )}

          {currentVersion && currentVersion.risks.length > 0 && (
            <Section title={`风险（${currentVersion.risks.length}）`}>
              <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13 }}>
                {currentVersion.risks.map((item, i) => (
                  <li key={i} style={{ marginBottom: 2 }}>{item}</li>
                ))}
              </ul>
            </Section>
          )}

          {/* Actions */}
          {!isDiscarded && (
            <div style={{ marginTop: 16, padding: '12px 0', borderTop: '1px solid var(--rp-normal-border)' }}>
              <Space wrap>
                <Button icon={<EditOutlined />} onClick={() => setEditOpen(true)}>
                  编辑并创建新版本
                </Button>
                <Tooltip title={refineDisabledReason}>
                  <Button
                    icon={<RobotOutlined />}
                    onClick={handleOpenRefineModal}
                    disabled={refineDisabled}
                  >
                    AI 优化
                  </Button>
                </Tooltip>
                {!isConfirmed && hasAdopted && (
                  <Button
                    type="primary"
                    icon={<CheckOutlined />}
                    onClick={handleConfirm}
                    loading={confirmMutation.isPending}
                  >
                    确认 Story
                  </Button>
                )}
                <Button danger icon={<DeleteOutlined />} onClick={handleDiscard} loading={discardMutation.isPending}>
                  废弃 Story
                </Button>
              </Space>
            </div>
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
            selectedVersionId={selectedVersionId}
            onAdopt={handleAdopt}
            onSelectVersion={handleSelectVersion}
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
      <StoryRefineModal
        open={refineModalOpen}
        storyId={storyId}
        storyNumber={story.storyNumber}
        storyTitle={story.title}
        baseVersionId={refineBaseVersionId}
        baseVersionNumber={refineBaseVersionNumber}
        onClose={() => setRefineModalOpen(false)}
        onSuccess={handleRefineSuccess}
      />
      <StoryVersionDiff
        storyId={storyId}
        leftVersionId={refineDiffLeftId}
        rightVersionId={refineDiffRightId}
        leftLabel={refineDiffLeftLabel}
        rightLabel={refineDiffRightLabel}
        open={refineDiffOpen}
        onClose={() => setRefineDiffOpen(false)}
      />
    </div>
  );
}

function Section({
  title,
  body,
  children,
  warning,
}: {
  title: string;
  body?: string;
  children?: React.ReactNode;
  warning?: boolean;
}) {
  return (
    <div
      style={{
        padding: '10px 12px',
        marginBottom: 8,
        border: `1px solid ${warning ? '#ffe58f' : 'var(--rp-normal-border)'}`,
        borderRadius: 6,
        background: warning ? '#fffbe6' : 'var(--rp-white)',
      }}
    >
      <div
        style={{
          fontSize: 12,
          fontWeight: 600,
          color: warning ? '#ad6800' : 'var(--rp-secondary)',
          marginBottom: body || children ? 6 : 0,
        }}
      >
        {warning && <WarningOutlined style={{ marginRight: 4 }} />}
        {title}
      </div>
      {body && (
        <div style={{ fontSize: 13, color: 'var(--rp-text, #333)', whiteSpace: 'pre-wrap' }}>
          {body}
        </div>
      )}
      {children}
    </div>
  );
}
