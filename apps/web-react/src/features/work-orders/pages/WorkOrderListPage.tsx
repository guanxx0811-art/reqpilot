import { useState } from 'react';
import { Button, Table, Tag, Input } from 'antd';
import { PlusOutlined, RightOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useProjectContext } from '@/features/projects/context';
import { useWorkOrders } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { CreateWorkOrderDialog } from '../components/CreateWorkOrderDialog';
import { getStatusStyle } from '@/lib/statusStyles';
import type { WorkOrderFamilyGroup } from '../schemas';
import dayjs from 'dayjs';

const PHASE_LABELS: Record<string, string> = {
  document_preparation: '文档准备',
  ai_review: 'AI 需求评审',
  human_review: '人工审核',
  requirement_registry: '记入需求登记表',
};

export function WorkOrderListPage() {
  const navigate = useNavigate();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  const { data: groups, isLoading, isError, error, refetch } = useWorkOrders(projectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [searchText, setSearchText] = useState('');

  if (!projectId) {
    return (
      <>
        <PageHeader title="需求工作单" description="管理需求工作单的完整流程" />
        <EmptyState title="尚未选择项目" description="请先在项目中心选择一个项目。" />
      </>
    );
  }

  if (isError) {
    return (
      <>
        <PageHeader title="需求工作单" description="管理需求工作单的完整流程" />
        <ErrorState
          message={error instanceof Error ? error.message : '无法加载工作单列表'}
          onRetry={() => refetch()}
        />
      </>
    );
  }

  if (isLoading) {
    return (
      <>
        <PageHeader title="需求工作单" description="管理需求工作单的完整流程" />
        <LoadingState tip="加载工作单列表…" />
      </>
    );
  }

  const nonEmptyGroups = groups ?? [];
  const filtered = searchText.trim()
    ? nonEmptyGroups.filter(
        (g) =>
          g.name.toLowerCase().includes(searchText.trim().toLowerCase()) ||
          (g.user_business_version ?? '')
            .toLowerCase()
            .includes(searchText.trim().toLowerCase()),
      )
    : nonEmptyGroups;

  const columns = [
    {
      title: '名称',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
    },
    {
      title: '业务版本',
      dataIndex: 'user_business_version',
      key: 'user_business_version',
      width: 100,
      render: (v: string | null) => v || '—',
    },
    {
      title: '工作流版本',
      key: 'workflow_version',
      width: 90,
      render: (_: unknown, record: WorkOrderFamilyGroup) =>
        `v${record.latest_workflow_version}`,
    },
    {
      title: '当前阶段',
      dataIndex: 'phase',
      key: 'phase',
      width: 130,
      render: (v: string) => {
        const label = PHASE_LABELS[v] ?? v;
        return (
          <Tag style={{ backgroundColor: 'var(--rp-secondary-purple-bg)', color: 'var(--rp-brand)', border: 'none' }}>
            {label}
          </Tag>
        );
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 90,
      render: (status: string) => {
        const style = getStatusStyle(status);
        return (
          <Tag style={{ backgroundColor: style.bg, color: style.color, border: 'none' }}>
            {style.label}
          </Tag>
        );
      },
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 160,
      render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
    },
    {
      title: '操作',
      key: 'actions',
      width: 90,
      render: (_: unknown, record: WorkOrderFamilyGroup) => {
        const effectiveWo = record.versions.find(
          (v) => v.workflow_version === (record.current_effective_version ?? record.latest_workflow_version),
        ) ?? record.versions[record.versions.length - 1];
        if (!effectiveWo) return null;
        return (
          <Button
            type="primary"
            size="small"
            icon={<RightOutlined />}
            onClick={() => navigate(`/work-orders/${effectiveWo.id}`)}
          >
            进入
          </Button>
        );
      },
    },
  ];

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader
        title="需求工作单"
        description={`当前项目：${currentProject.name}`}
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            新建工作单
          </Button>
        }
      />

      <div style={{ display: 'flex', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <Input
          placeholder="搜索工作单名称…"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          allowClear
          style={{ width: 300 }}
        />
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>
          共 {filtered.length} 个工作单族
        </span>
      </div>

      {nonEmptyGroups.length === 0 ? (
        <EmptyState
          title="暂无工作单"
          description="创建您的第一个需求工作单，开始 AI 需求评审。"
          actionLabel="新建工作单"
          onAction={() => setCreateOpen(true)}
        />
      ) : filtered.length === 0 ? (
        <EmptyState title="没有匹配的工作单" description="尝试调整搜索条件。" />
      ) : (
        <Table
          dataSource={filtered}
          columns={columns}
          rowKey="family_id"
          size="middle"
          pagination={false}
        />
      )}

      <CreateWorkOrderDialog
        projectId={projectId}
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={(id) => navigate(`/work-orders/${id}`)}
      />
    </div>
  );
}
