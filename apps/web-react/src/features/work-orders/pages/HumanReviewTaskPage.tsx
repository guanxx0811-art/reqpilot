import { useState, useMemo } from 'react';
import { Button, Table, Tag, Input, Select, Space } from 'antd';
import { RightOutlined, EyeOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useProjectContext } from '@/features/projects/context';
import { useWorkOrders } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { getStatusStyle } from '@/lib/statusStyles';
import type { WorkOrderFamilyGroup, WorkOrder } from '../schemas';
import dayjs from 'dayjs';

const PHASE_LABELS: Record<string, string> = {
  human_review: '人工审核',
  requirement_registration: '记入需求登记表',
};

const STATUS_OPTIONS = [
  { value: '', label: '全部' },
  { value: 'awaiting_human_review', label: '待审核' },
  { value: 'human_review_in_progress', label: '审核中' },
  { value: 'registration_failed', label: '登记失败' },
  { value: 'completed', label: '已完成' },
];

const REVIEW_PHASES = new Set(['human_review', 'requirement_registration']);

// Extract the effective WorkOrder from a family group
function effectiveWO(g: WorkOrderFamilyGroup): WorkOrder | undefined {
  return (
    g.versions.find(
      (v) => v.workflow_version === (g.current_effective_version ?? g.latest_workflow_version),
    ) ?? g.versions[g.versions.length - 1]
  );
}

export function HumanReviewTaskPage() {
  const navigate = useNavigate();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;
  const { data: groups, isLoading, isError, error, refetch } = useWorkOrders(projectId);
  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Filter to only human-review relevant work orders
  const reviewGroups = useMemo(() => {
    if (!groups) return [];
    return groups.filter((g) => REVIEW_PHASES.has(g.phase));
  }, [groups]);

  const filtered = useMemo(() => {
    let result = reviewGroups;
    if (statusFilter) {
      result = result.filter((g) => g.status === statusFilter);
    }
    const q = searchText.trim().toLowerCase();
    if (q) {
      result = result.filter((g) => g.name.toLowerCase().includes(q));
    }
    return result;
  }, [reviewGroups, searchText, statusFilter]);

  const pendingCount = reviewGroups.filter(
    (g) => g.status === 'awaiting_human_review' || g.status === 'human_review_in_progress',
  ).length;

  // ── No project ──
  if (!projectId) {
    return (
      <>
        <PageHeader title="人工审核任务" description="待审核的需求工作单" />
        <EmptyState title="尚未选择项目" description="请先在项目中心选择一个项目。" />
      </>
    );
  }

  if (isError) {
    return (
      <>
        <PageHeader title="人工审核任务" description="待审核的需求工作单" />
        <ErrorState
          message={error instanceof Error ? error.message : '无法加载审核任务'}
          onRetry={() => refetch()}
        />
      </>
    );
  }

  if (isLoading) {
    return (
      <>
        <PageHeader title="人工审核任务" description="待审核的需求工作单" />
        <LoadingState tip="加载审核任务…" />
      </>
    );
  }

  const columns = [
    { title: '工作单名称', dataIndex: 'name', key: 'name', ellipsis: true },
    {
      title: '工作流版本',
      key: 'version',
      width: 90,
      render: (_: unknown, r: WorkOrderFamilyGroup) => `v${r.latest_workflow_version}`,
    },
    {
      title: '业务版本',
      dataIndex: 'user_business_version',
      key: 'bizVersion',
      width: 100,
      render: (v: string | null) => v || '—',
    },
    {
      title: '当前阶段',
      dataIndex: 'phase',
      key: 'phase',
      width: 130,
      render: (v: string) => (
        <Tag style={{ backgroundColor: 'var(--rp-secondary-purple-bg)', color: 'var(--rp-brand)', border: 'none' }}>
          {PHASE_LABELS[v] ?? v}
        </Tag>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (s: string) => {
        const style = getStatusStyle(s);
        return <Tag style={{ backgroundColor: style.bg, color: style.color, border: 'none' }}>{style.label}</Tag>;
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
      width: 160,
      render: (_: unknown, record: WorkOrderFamilyGroup) => {
        const wo = effectiveWO(record);
        if (!wo) return null;
        const isFailed = record.status === 'registration_failed';
        const hasProgress = record.status === 'human_review_in_progress';
        return (
          <Space size={4}>
            <Button
              type="primary"
              size="small"
              icon={isFailed ? <EyeOutlined /> : <RightOutlined />}
              onClick={() => navigate(`/work-orders/${wo.id}`)}
            >
              {isFailed ? '查看登记失败' : hasProgress ? '继续审核' : '开始审核'}
            </Button>
          </Space>
        );
      },
    },
  ];

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader
        title="人工审核任务"
        description={`当前项目：${currentProject.name}  |  待处理：${pendingCount}`}
      />

      <div style={{ display: 'flex', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <Input
          placeholder="搜索工作单名称…"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          allowClear
          style={{ width: 300 }}
        />
        <Select
          value={statusFilter}
          onChange={setStatusFilter}
          options={STATUS_OPTIONS}
          style={{ width: 130 }}
        />
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>
          共 {filtered.length} 项
        </span>
      </div>

      {reviewGroups.length === 0 ? (
        <EmptyState
          title="暂无审核任务"
          description="当前项目没有需要人工审核的工作单。请先创建工作单并完成 AI 评审。"
        />
      ) : filtered.length === 0 ? (
        <EmptyState title="没有匹配的任务" description="尝试调整状态筛选。" />
      ) : (
        <Table dataSource={filtered} columns={columns} rowKey="family_id" size="middle" pagination={false} />
      )}
    </div>
  );
}
