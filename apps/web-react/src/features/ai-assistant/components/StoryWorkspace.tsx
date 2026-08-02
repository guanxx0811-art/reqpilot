import { useState, useEffect, useMemo } from 'react';
import { Spin, Button, Empty, message } from 'antd';
import { PlusOutlined, DownloadOutlined } from '@ant-design/icons';
import { useStories, useReadiness, useGenerateStories } from '../story-hooks';
import { StoryListPanel } from './StoryListPanel';
import { StoryDetailPanel } from './StoryDetailPanel';
import { GenerationConfirmModal } from './GenerationConfirmModal';
import { ExportModal } from './ExportModal';
import type { UserStorySummaryView } from '../story-schemas';
import styles from './StoryWorkspace.module.css';

interface StoryWorkspaceProps {
  sessionId: string;
  sessionMode?: 'temporary' | 'project';
  onReturnToChat?: () => void;
}

export function StoryWorkspace({ sessionId, sessionMode, onReturnToChat }: StoryWorkspaceProps) {
  const [selectedStoryId, setSelectedStoryId] = useState<string | undefined>(undefined);
  const [workOrderSelectedIds, setWorkOrderSelectedIds] = useState<string[]>([]);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const { data: stories, isLoading, isError, refetch } = useStories(sessionId);
  const { data: readiness } = useReadiness(sessionId);
  const generateMutation = useGenerateStories();

  const selectedStory: UserStorySummaryView | undefined = useMemo(
    () => (stories && selectedStoryId
      ? stories.find((s) => s.id === selectedStoryId)
      : undefined),
    [stories, selectedStoryId],
  );

  const doGenerate = (acknowledgePartial: boolean) => {
    generateMutation.mutate(
      { sessionId, acknowledgePartial },
      {
        onSuccess: () => message.success('User Stories 生成完成'),
        onError: (e) => message.error(e instanceof Error ? e.message : '生成失败'),
      },
    );
  };

  const handleGenerate = () => {
    if (readiness?.status === 'partial') {
      setConfirmOpen(true);
    } else {
      doGenerate(false);
    }
  };

  // Clear WorkOrder selection when sessionId changes
  useEffect(() => {
    setWorkOrderSelectedIds([]);
  }, [sessionId]);

  // Auto-select first story when stories load and none selected
  useEffect(() => {
    if (stories && stories.length > 0 && !selectedStoryId) {
      setSelectedStoryId(stories[0].id);
    }
  }, [stories, selectedStoryId]);

  if (isLoading) {
    return (
      <div className={styles.workspace}>
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Spin size="small" />
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className={styles.workspace}>
        <div className={styles.emptyState}>
          <div>
            <p>加载失败</p>
            <Button onClick={() => refetch()}>重试</Button>
          </div>
        </div>
      </div>
    );
  }

  const hasStories = stories && stories.length > 0;

  // ── Empty state ──
  if (!hasStories) {
    const isInsufficient = readiness?.status === 'insufficient';
    const isPartial = readiness?.status === 'partial';

    return (
      <div className={styles.workspace}>
        <div className={styles.emptyState}>
          <div style={{ maxWidth: 500 }}>
            <Empty description="暂无 User Stories" />
            <p style={{ color: 'var(--rp-secondary)', fontSize: 13, marginBottom: 16 }}>
              {isInsufficient
                ? '请返回对话模式补充更多信息后再生成'
                : '点击下方按钮根据当前对话内容生成 User Stories'}
            </p>
            {isPartial && (
              <p style={{ color: 'var(--rp-warning-text)', fontSize: 12 }}>
                部分内容未确认，生成时需要确认将其作为假设带入
              </p>
            )}
            {!isInsufficient && (
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={handleGenerate}
                loading={generateMutation.isPending}
              >
                生成 User Stories
              </Button>
            )}
            {isInsufficient && (
              <Button onClick={() => onReturnToChat?.()}>返回对话继续补充</Button>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ── Stories exist ──
  return (
    <>
      <div className={styles.workspaceRoot}>
        <div className={styles.headerBar}>
          <span className={styles.headerTitle}>User Stories 工作区</span>
          <Button
            icon={<DownloadOutlined />}
            onClick={() => setExportOpen(true)}
          >
            导出
          </Button>
        </div>
        <div className={styles.workspace}>
        <div className={styles.listPanel}>
          <StoryListPanel
            stories={stories}
            selectedStoryId={selectedStoryId}
            onSelect={setSelectedStoryId}
            sessionId={sessionId}
            isTemporarySession={sessionMode === 'temporary'}
            workOrderSelectedIds={workOrderSelectedIds}
            onWorkOrderSelectionChange={setWorkOrderSelectedIds}
          />
        </div>
        <div className={styles.detailPanel}>
          {selectedStoryId ? (
            <StoryDetailPanel storyId={selectedStoryId} />
          ) : (
            <div className={styles.emptyState}>
              请从左侧选择一个 Story
            </div>
          )}
        </div>
      </div>
      </div>
    <GenerationConfirmModal
      open={confirmOpen}
      sessionId={sessionId}
      onConfirm={() => {
        setConfirmOpen(false);
        doGenerate(true);
      }}
      onCancel={() => setConfirmOpen(false)}
      isGenerating={generateMutation.isPending}
    />
    <ExportModal
      open={exportOpen}
      onClose={() => setExportOpen(false)}
      sessionId={sessionId}
      selectedStory={selectedStory}
      stories={stories ?? []}
    />
  </>
  );
}
