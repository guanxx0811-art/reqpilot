import { useState } from 'react';
import { Button, Table, Tag, Input, Select } from 'antd';
import { PlusOutlined, RightOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useProjectContext } from '@/features/projects/context';
import { useWorkOrders } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { CreateWorkOrderDialog } from '../components/CreateWorkOrderDialog';
import { label } from '@/lib/labels';
import type { WorkOrderFamilyGroup } from '../schemas';
import dayjs from 'dayjs';

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'draft', label: label.workOrderStatus('draft') },
  { value: 'ai_review_queued', label: label.workOrderStatus('ai_review_queued') },
  { value: 'ai_review_running', label: label.workOrderStatus('ai_review_running') },
  { value: 'ai_review_pending_confirmation', label: label.workOrderStatus('ai_review_pending_confirmation') },
  { value: 'awaiting_human_review', label: label.workOrderStatus('awaiting_human_review') },
  { value: 'human_review_in_progress', label: label.workOrderStatus('human_review_in_progress') },
  { value: 'registration_in_progress', label: label.workOrderStatus('registration_in_progress') },
  { value: 'registration_failed', label: label.workOrderStatus('registration_failed') },
  { value: 'completed', label: label.workOrderStatus('completed') },
];

export function WorkOrderListPage() {
  const navigate = useNavigate();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;
  const { data: groups, isLoading, isError, error, refetch } = useWorkOrders(projectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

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
        <ErrorState message={error instanceof Error ? error.message : '无法加载工作单列表'} onRetry={() => refetch()} />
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
  const filtered = nonEmptyGroups.filter(g => {
    if (statusFilter && g.status !== statusFilter) return false;
    if (searchText.trim()) {
      const q = searchText.trim().toLowerCase();
      return g.name.toLowerCase().includes(q) || (g.user_business_version ?? '').toLowerCase().includes(q);
    }
    return true;
  });

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name', ellipsis: true },
    { title: '业务版本', dataIndex: 'user_business_version', key: 'bv', width: 100, render: (v: string | null) => v || '—' },
    { title: '工作流版本', key: 'wv', width: 90, render: (_: unknown, r: WorkOrderFamilyGroup) => `v${r.latest_workflow_version}` },
    {
      title: '当前阶段', dataIndex: 'phase', key: 'phase', width: 140,
      render: (v: string) => <Tag style={{ backgroundColor: 'var(--rp-secondary-purple-bg)', color: 'var(--rp-brand)', border: 'none' }}>{label.workOrderPhase(v)}</Tag>,
    },
    {
      title: '状态', dataIndex: 'status', key: 'status', width: 150,
      render: (v: string) => {
        const labels: Record<string, string> = {
          draft: '草稿', ai_review_queued: 'AI 评审排队中', ai_review_running: 'AI 评审中', ai_review_pending_confirmation: '待确认',
          awaiting_human_review: '待人工审核', human_review_in_progress: '人工审核中', registration_in_progress: '登记中', registration_failed: '登记失败', completed: '已完成',
        };
        const styleMap: Record<string, string> = {
          draft: 'default', ai_review_queued: 'processing', ai_review_running: 'processing', ai_review_pending_confirmation: 'warning',
          awaiting_human_review: 'warning', human_review_in_progress: 'processing', registration_in_progress: 'processing', registration_failed: 'error', completed: 'success',
        };
        return <Tag color={styleMap[v] ?? 'default'}>{labels[v] ?? v}</Tag>;
      },
    },
    { title: '更新时间', dataIndex: 'updated_at', key: 'ts', width: 160, render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm') },
    {
      title: '操作', key: 'actions', width: 80,
      render: (_: unknown, r: WorkOrderFamilyGroup) => {
        const effectiveWo = r.versions.find(v => v.workflow_version === (r.current_effective_version ?? r.latest_workflow_version)) ?? r.versions[r.versions.length - 1];
        if (!effectiveWo) return null;
        return <Button type="primary" size="small" icon={<RightOutlined />} onClick={() => navigate(`/work-orders/${effectiveWo.id}`)}>进入</Button>;
      },
    },
  ];

  return (
    <div style={{ maxWidth: 1440, margin: '0 auto', width: '100%' }}>
      <PageHeader title="需求工作单" description={`当前项目：${currentProject.name}`}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>新建工作单</Button>}
      />
      <div style={{ display: 'flex', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <Input placeholder="搜索工作单名称…" value={searchText} onChange={e => setSearchText(e.target.value)} allowClear style={{ width: 300 }} />
        <Select value={statusFilter} onChange={setStatusFilter} options={STATUS_OPTIONS} style={{ width: 150 }} />
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>共 {filtered.length} 个工作单族</span>
      </div>
      {nonEmptyGroups.length === 0 ? (
        <EmptyState title="暂无工作单" description="创建您的第一个需求工作单，开始 AI 需求评审。" actionLabel="新建工作单" onAction={() => setCreateOpen(true)} />
      ) : filtered.length === 0 ? (
        <EmptyState title="没有匹配的工作单" description="尝试调整搜索条件。" />
      ) : (
        <Table dataSource={filtered} columns={columns} rowKey="family_id" size="middle" pagination={false} scroll={{ x: 900 }} />
      )}
      <CreateWorkOrderDialog projectId={projectId} open={createOpen} onClose={() => setCreateOpen(false)} onCreated={(id) => navigate(`/work-orders/${id}`)} />
    </div>
  );
}
