import { useState, useCallback } from 'react';
import { Button, Alert, Card, Tag, Drawer, Spin, List, Space } from 'antd';
import {
  CheckCircleOutlined,
  ExclamationCircleOutlined,
  FileTextOutlined,
  LinkOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import type { WorkOrderGroupingConfirm, WorkOrderStorySnapshot } from '../grouping-schemas';
import type { GroupingErrorCode } from '../grouping-schemas';
import { getWorkOrderGroupingApi } from '../grouping-api';

interface CreationResultStepProps {
  result: WorkOrderGroupingConfirm | null;
  projectId: string;
  onClose: () => void;
  error: { code: GroupingErrorCode | 'NOT_PROJECT'; message: string } | null;
  onRetry: () => void;
}

export function CreationResultStep({
  result,
  projectId,
  onClose,
  error,
  onRetry,
}: CreationResultStepProps) {
  const navigate = useNavigate();
  const [snapshotDrawerOpen, setSnapshotDrawerOpen] = useState(false);
  const [snapshots, setSnapshots] = useState<WorkOrderStorySnapshot[]>([]);
  const [snapshotLoading, setSnapshotLoading] = useState(false);

  const handleViewWorkOrder = useCallback(
    (workOrderId: string) => {
      if (projectId) {
        navigate(`/projects/${projectId}/work-orders/${workOrderId}`);
      } else {
        navigate(`/work-orders/${workOrderId}`);
      }
    },
    [navigate, projectId],
  );

  const handleViewSnapshot = useCallback(async (workOrderId: string) => {
    setSnapshotDrawerOpen(true);
    setSnapshotLoading(true);
    try {
      const api = getWorkOrderGroupingApi();
      const data = await api.fetchWorkOrderStorySnapshots(workOrderId);
      setSnapshots(data);
    } catch {
      setSnapshots([]);
    } finally {
      setSnapshotLoading(false);
    }
  }, []);

  const handleCloseSnapshot = useCallback(() => {
    setSnapshotDrawerOpen(false);
    setSnapshots([]);
  }, []);

  // ── Error state ──
  if (error) {
    const isRetryable =
      error.code === 'NETWORK_ERROR' ||
      error.code === 'UNEXPECTED_ERROR';

    return (
      <div>
        <Alert
          type="error"
          showIcon
          icon={<ExclamationCircleOutlined />}
          message="创建失败"
          description={error.message}
          style={{ marginBottom: 16 }}
        />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button onClick={onClose}>关闭</Button>
          {isRetryable && (
            <Button type="primary" onClick={onRetry}>
              重试（不会重复创建）
            </Button>
          )}
        </div>
      </div>
    );
  }

  // ── Loading state (should not normally happen in result step) ──
  if (!result) {
    return (
      <div style={{ textAlign: 'center', padding: 40 }}>
        <Spin />
      </div>
    );
  }

  // ── Success state ──
  return (
    <div>
      <Alert
        type="success"
        showIcon
        icon={<CheckCircleOutlined />}
        message={
          result.isReplay
            ? 'WorkOrder 已存在（重复请求回放）'
            : `成功创建 ${result.createdWorkOrders.length} 个 WorkOrder，${result.snapshotCount} 个 Story 快照`
        }
        style={{ marginBottom: 16 }}
      />

      {result.isReplay && (
        <Alert
          type="info"
          showIcon
          message="检测到重复请求，已返回之前创建的结果，未创建新的 WorkOrder。"
          style={{ marginBottom: 16 }}
        />
      )}

      <div style={{ maxHeight: 400, overflow: 'auto' }}>
        {result.createdWorkOrders.map((mapping) => (
          <Card
            key={mapping.workOrderId}
            size="small"
            style={{ marginBottom: 12 }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
              }}
            >
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontWeight: 500, fontSize: 14, marginBottom: 4 }}>
                  <FileTextOutlined style={{ marginRight: 6, color: 'var(--rp-purple, #7f56d9)' }} />
                  {mapping.workOrderId}
                </div>
                <div style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
                  Story 快照: {mapping.storyIds.map((sid) => (
                    <Tag key={sid} style={{ fontSize: 11 }}>
                      {sid.slice(0, 8)}...
                    </Tag>
                  ))}
                </div>
              </div>
              <Space style={{ flexShrink: 0, marginLeft: 12 }}>
                <Button
                  size="small"
                  icon={<LinkOutlined />}
                  onClick={() => handleViewWorkOrder(mapping.workOrderId)}
                >
                  查看
                </Button>
                <Button
                  size="small"
                  icon={<FileTextOutlined />}
                  onClick={() => handleViewSnapshot(mapping.workOrderId)}
                >
                  查看快照
                </Button>
              </Space>
            </div>
          </Card>
        ))}
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}>
        <Button type="primary" onClick={onClose}>
          关闭
        </Button>
      </div>

      {/* Snapshot Drawer */}
      <Drawer
        title={`Story 快照 — WorkOrder`}
        open={snapshotDrawerOpen}
        onClose={handleCloseSnapshot}
        width={480}
      >
        {snapshotLoading ? (
          <div style={{ textAlign: 'center', padding: 40 }}>
            <Spin />
          </div>
        ) : snapshots.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 40, color: 'var(--rp-secondary)' }}>
            暂无快照数据
          </div>
        ) : (
          <List
            dataSource={snapshots}
            renderItem={(snap) => (
              <List.Item>
                <div style={{ width: '100%' }}>
                  <div style={{ fontWeight: 500, fontSize: 14, marginBottom: 4 }}>
                    #{snap.storyNumber} {snap.title}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
                    <Space size={12}>
                      <span>快照版本: v{snap.versionNumber}</span>
                      <span>Schema: v{snap.snapshotSchemaVersion}</span>
                    </Space>
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--rp-secondary)', marginTop: 4 }}>
                    <Space size={12}>
                      <span>Checksum: {snap.snapshotChecksum.slice(0, 16)}...</span>
                      <span>Source Refs: {snap.sourceRefCount}</span>
                      {snap.containsAssumptions && (
                        <Tag color="warning" style={{ fontSize: 10 }}>
                          含假设
                        </Tag>
                      )}
                    </Space>
                  </div>
                  {snap.createdAt && (
                    <div style={{ fontSize: 11, color: 'var(--rp-secondary)', marginTop: 2 }}>
                      创建时间: {snap.createdAt}
                    </div>
                  )}
                </div>
              </List.Item>
            )}
          />
        )}
      </Drawer>
    </div>
  );
}
