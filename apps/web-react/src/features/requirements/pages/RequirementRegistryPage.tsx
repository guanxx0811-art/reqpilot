import { useState } from 'react';
import { Button, Table, Tag, Input, Select, Space, Typography } from 'antd';
import { useNavigate } from 'react-router-dom';
import { useProjectContext } from '@/features/projects/context';
import { useRequirements } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { label } from '@/lib/labels';
import { getStatusStyle } from '@/lib/statusStyles';
import dayjs from 'dayjs';

const { Text } = Typography;

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'confirmed', label: '已确认' },
  { value: 'needs_clarification', label: '待澄清' },
  { value: 'superseded', label: '已取代' },
];
const TYPE_OPTIONS = [
  { value: '', label: '全部类型' },
  ...['functional', 'business_rule', 'permission', 'non_functional', 'data', 'integration'].map(t => ({ value: t, label: label.requirementType(t) })),
];

export function RequirementRegistryPage() {
  const navigate = useNavigate();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;
  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const { data: reqs, isLoading, isError, error, refetch } = useRequirements(projectId, { status: statusFilter || undefined, requirement_type: typeFilter || undefined });

  const filtered = (reqs ?? []).filter(r => {
    if (!searchText.trim()) return true;
    const q = searchText.trim().toLowerCase();
    return (r.title ?? '').toLowerCase().includes(q) || r.origin_key.toLowerCase().includes(q) || r.id.toLowerCase().includes(q);
  });

  if (!projectId) { return <><PageHeader title="需求登记表" description="正式需求记录" /><EmptyState title="尚未选择项目" /></>; }
  if (isError) { return <><PageHeader title="需求登记表" description="正式需求记录" /><ErrorState message={error instanceof Error ? error.message : '无法加载需求列表'} onRetry={() => refetch()} /></>; }
  if (isLoading) { return <><PageHeader title="需求登记表" description="正式需求记录" /><LoadingState tip="加载需求列表…" /></>; }

  const columns = [
    {
      title: 'Requirement ID', dataIndex: 'id', key: 'id', width: 220,
      render: (v: string) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => navigate(`/requirements/${v}`)}>
            <Text code style={{ fontSize: 12 }}>{v.slice(0, 12)}…</Text>
          </Button>
        </Space>
      ),
    },
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true, render: (v: string | null) => v || '(无标题)' },
    { title: '类型', dataIndex: 'requirement_type', key: 'type', width: 110, render: (v: string | null) => v ? <Tag>{label.requirementType(v)}</Tag> : '—' },
    { title: '版本', dataIndex: 'current_version', key: 'ver', width: 70, render: (v: number) => `v${v}` },
    { title: '状态', dataIndex: 'status', key: 'status', width: 100, render: (v: string) => { const s = getStatusStyle(v); return <Tag style={{ backgroundColor: s.bg, color: s.color, border: 'none' }}>{s.label}</Tag>; } },
    { title: '风险', dataIndex: 'risk_level', key: 'risk', width: 90, render: (v: string | null) => v ? <Tag color={v === 'high' || v === 'critical' ? 'error' : v === 'medium' ? 'warning' : 'default'}>{label.risk(v)}</Tag> : '—' },
    { title: '创建时间', dataIndex: 'created_at', key: 'ts', width: 160, render: (v: string | null) => v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—' },
  ];

  return (
    <div style={{ maxWidth: 1440, margin: '0 auto', width: '100%' }}>
      <PageHeader title="需求登记表" description={`当前项目：${currentProject.name}  |  正式需求 ${reqs?.length ?? 0} 条`} />
      <div style={{ display: 'flex', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <Input placeholder="搜索标题或 ID…" value={searchText} onChange={e => setSearchText(e.target.value)} allowClear style={{ width: 280 }} />
        <Select value={statusFilter} onChange={setStatusFilter} options={STATUS_OPTIONS} style={{ width: 120 }} />
        <Select value={typeFilter} onChange={setTypeFilter} options={TYPE_OPTIONS} style={{ width: 130 }} />
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>共 {filtered.length} 条</span>
      </div>
      {!reqs || reqs.length === 0 ? (
        <EmptyState title="暂无正式需求" description="完成人工审核后，需求将自动记入此登记表。" />
      ) : filtered.length === 0 ? (
        <EmptyState title="没有匹配的需求" />
      ) : (
        <Table dataSource={filtered} columns={columns} rowKey="id" size="middle" pagination={{ pageSize: 20, showTotal: t => `共 ${t} 条` }} scroll={{ x: 1000 }} />
      )}
    </div>
  );
}
