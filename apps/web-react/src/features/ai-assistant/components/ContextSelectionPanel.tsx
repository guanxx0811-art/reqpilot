import { useState } from 'react';
import { Button, Tag, Tooltip, Select, message } from 'antd';
import { PlusOutlined, CloseOutlined, WarningOutlined } from '@ant-design/icons';
import { useContextSelections, useSession, useAddContextSelection, useRemoveContextSelection } from '../hooks';
import { AssistantApiError } from '../api/errors';
import styles from './ContextSelectionPanel.module.css';

interface ContextSelectionPanelProps {
  sessionId: string;
}

// Mock available resources for adding context
const MOCK_RESOURCES = [
  {
    value: '80000000-0000-4000-a000-000000000001',
    label: '支付系统需求文档 v2.3',
    type: 'document_version' as const,
  },
  {
    value: '80000000-0000-4000-a000-000000000002',
    label: '用户中心 PRD v1.5',
    type: 'document_version' as const,
  },
  {
    value: '90000000-0000-4000-a000-000000000001',
    label: '订单管理需求 v3.1',
    type: 'requirement_version' as const,
  },
];

export function ContextSelectionPanel({
  sessionId,
}: ContextSelectionPanelProps) {
  const { data: session } = useSession(sessionId);
  const { data: contextSelections, isLoading } = useContextSelections(sessionId);
  const addMutation = useAddContextSelection();
  const removeMutation = useRemoveContextSelection();

  const [selectedResource, setSelectedResource] = useState<string | undefined>(
    undefined,
  );

  const isTemporary = session?.mode === 'temporary';

  const handleAdd = async () => {
    if (!selectedResource) return;
    const resource = MOCK_RESOURCES.find((r) => r.value === selectedResource);
    if (!resource) return;
    try {
      await addMutation.mutateAsync({
        sessionId,
        contextType: resource.type,
        resourceId: resource.value,
      });
      setSelectedResource(undefined);
      message.success('已添加');
    } catch (e) {
      if (e instanceof AssistantApiError) {
        message.error(e.message);
      }
    }
  };

  const handleRemove = async (selectionId: string) => {
    try {
      await removeMutation.mutateAsync({ sessionId, selectionId });
      message.success('已移除');
    } catch {
      message.error('移除失败');
    }
  };

  const getAvailableResources = () => {
    if (!contextSelections) return MOCK_RESOURCES;
    const selectedIds = new Set(
      contextSelections.map((c) => c.resourceId),
    );
    return MOCK_RESOURCES.filter((r) => !selectedIds.has(r.value));
  };

  return (
    <div className={styles.panel}>
      <div className={styles.header}>上下文选择</div>

      <div className={styles.content}>
        {/* Project info */}
        {session?.projectName && (
          <div className={styles.projectInfo}>
            <div className={styles.projectName}>{session.projectName}</div>
            {session.projectId && (
              <div className={styles.projectDesc}>
                项目 ID：{session.projectId.slice(0, 8)}…
              </div>
            )}
          </div>
        )}

        {/* Temporary session notice */}
        {isTemporary && (
          <div className={styles.forbidden}>
            <WarningOutlined style={{ marginRight: 6 }} />
            临时会话不支持选择项目资料
          </div>
        )}

        {/* Loading */}
        {isLoading && (
          <div className={styles.emptyState}>加载中…</div>
        )}

        {/* Context list */}
        {!isLoading && contextSelections && contextSelections.length > 0 && (
          <div>
            {contextSelections.map((ctx) => (
              <div key={ctx.id} className={styles.contextItem}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div
                    className={styles.contextLabel}
                    style={
                      !ctx.available
                        ? { textDecoration: 'line-through', color: 'var(--rp-secondary)' }
                        : undefined
                    }
                  >
                    {!ctx.available && (
                      <Tooltip title="来源当前不可用">
                        <WarningOutlined
                          style={{ color: 'var(--rp-warning)', marginRight: 4 }}
                        />
                      </Tooltip>
                    )}
                    {ctx.resourceLabel}
                  </div>
                  <div className={styles.contextTags}>
                    <Tag style={{ fontSize: 11 }}>
                      {ctx.contextType === 'document_version' ? '文档' : '需求'}
                    </Tag>
                    {ctx.isDefault && (
                      <Tag color="blue" style={{ fontSize: 11 }}>
                        默认
                      </Tag>
                    )}
                    {ctx.isTempAdded && (
                      <Tag color="purple" style={{ fontSize: 11 }}>
                        仅本轮
                      </Tag>
                    )}
                    {ctx.isTempExcluded && (
                      <Tag color="orange" style={{ fontSize: 11 }}>
                        本轮排除
                      </Tag>
                    )}
                  </div>
                </div>
                {!isTemporary && (
                  <Button
                    type="text"
                    size="small"
                    icon={<CloseOutlined />}
                    onClick={() => handleRemove(ctx.id)}
                    aria-label={`移除 ${ctx.resourceLabel}`}
                  />
                )}
              </div>
            ))}
          </div>
        )}

        {/* Empty */}
        {!isLoading && (!contextSelections || contextSelections.length === 0) && (
          <div className={styles.emptyState}>
            {isTemporary
              ? '临时会话无项目上下文'
              : '尚未选择项目资料'}
          </div>
        )}

        {/* Add context */}
        {!isTemporary && (
          <div className={styles.addSection}>
            <div
              style={{
                fontSize: 13,
                fontWeight: 500,
                color: 'var(--rp-title)',
                marginBottom: 8,
              }}
            >
              添加资料
            </div>
            <Select
              value={selectedResource}
              onChange={setSelectedResource}
              placeholder="选择项目文档或需求版本"
              options={getAvailableResources().map((r) => ({
                value: r.value,
                label: r.label,
              }))}
              style={{ width: '100%', marginBottom: 8 }}
              allowClear
              aria-label="选择资料"
            />
            <Button
              icon={<PlusOutlined />}
              onClick={handleAdd}
              disabled={!selectedResource}
              loading={addMutation.isPending}
              block
              aria-label="添加资料"
            >
              添加
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
