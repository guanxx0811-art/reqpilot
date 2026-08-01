import { Drawer, Timeline, Tag, Spin, Empty } from 'antd';
import { useRevisions } from '../hooks';

interface RevisionHistoryDrawerProps {
  sessionId: string;
  itemId: string;
  open: boolean;
  onClose: () => void;
}

const SOURCE_LABELS: Record<string, string> = {
  ai_delta: 'AI 增量',
  user_edit: '用户编辑',
  user_confirm: '用户确认',
  ai_proposal: 'AI 建议',
};

export function RevisionHistoryDrawer({
  sessionId,
  itemId,
  open,
  onClose,
}: RevisionHistoryDrawerProps) {
  const { data: revisions, isLoading } = useRevisions(sessionId, itemId);

  return (
    <Drawer
      title="修订历史"
      open={open}
      onClose={onClose}
      width={480}
    >
      {isLoading && (
        <div style={{ textAlign: 'center', padding: '40px 0' }}>
          <Spin size="small" />
        </div>
      )}

      {!isLoading && (!revisions || revisions.length === 0) && (
        <Empty description="暂无修订记录" />
      )}

      {!isLoading && revisions && revisions.length > 0 && (
        <Timeline
          items={revisions.map((rev) => ({
            children: (
              <div>
                <div
                  style={{
                    marginBottom: 4,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <Tag>{SOURCE_LABELS[rev.source] ?? rev.source}</Tag>
                  <span style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
                    {new Date(rev.createdAt).toLocaleString('zh-CN')}
                  </span>
                </div>
                <div
                  style={{
                    fontSize: 13,
                    color: 'var(--rp-text, #333)',
                    marginBottom: 4,
                  }}
                >
                  <div
                    style={{
                      textDecoration: 'line-through',
                      color: 'var(--rp-secondary)',
                      marginBottom: 2,
                    }}
                  >
                    {rev.previousContent.slice(0, 80)}
                    {rev.previousContent.length > 80 ? '…' : ''}
                  </div>
                  <div style={{ fontWeight: 500 }}>
                    {rev.newContent != null ? rev.newContent : '（后端未提供该历史快照）'}
                  </div>
                </div>
              </div>
            ),
          }))}
        />
      )}
    </Drawer>
  );
}
