import { useState } from 'react';
import { Button, Table, Tag, Input, Select, Drawer, Descriptions, Space, Divider, Typography, App } from 'antd';
import { useNavigate } from 'react-router-dom';
import { useProjectContext } from '@/features/projects/context';
import { useRequirements, useRequirementDetail } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { label } from '@/lib/labels';
import { getStatusStyle } from '@/lib/statusStyles';
import type { RequirementSummary, EvidenceSummary } from '../schemas';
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
  const { message: msg } = App.useApp();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;
  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [detailId, setDetailId] = useState<string | null>(null);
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
          <Text code copyable={{ text: v, onCopy: () => msg.success('已复制') }} style={{ fontSize: 12 }}>{v.slice(0, 12)}…</Text>
        </Space>
      ),
    },
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true, render: (v: string | null) => v || '(无标题)' },
    { title: '类型', dataIndex: 'requirement_type', key: 'type', width: 110, render: (v: string | null) => v ? <Tag>{label.requirementType(v)}</Tag> : '—' },
    { title: '版本', dataIndex: 'current_version', key: 'ver', width: 70, render: (v: number) => `v${v}` },
    { title: '状态', dataIndex: 'status', key: 'status', width: 100, render: (v: string) => { const s = getStatusStyle(v); return <Tag style={{ backgroundColor: s.bg, color: s.color, border: 'none' }}>{s.label}</Tag>; } },
    { title: '风险', dataIndex: 'risk_level', key: 'risk', width: 90, render: (v: string | null) => v ? <Tag color={v === 'high' || v === 'critical' ? 'error' : v === 'medium' ? 'warning' : 'default'}>{label.risk(v)}</Tag> : '—' },
    { title: '创建时间', dataIndex: 'created_at', key: 'ts', width: 160, render: (v: string | null) => v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—' },
    { title: '操作', key: 'actions', width: 80, render: (_: unknown, r: RequirementSummary) => <Button type="link" size="small" onClick={() => setDetailId(r.id)}>详情</Button> },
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
      {detailId && <RequirementDetailDrawer projectId={projectId} requirementId={detailId} open={!!detailId} onClose={() => setDetailId(null)} onNavigate={navigate} />}
    </div>
  );
}

function RequirementDetailDrawer({ projectId, requirementId, open, onClose, onNavigate }: { projectId: string; requirementId: string; open: boolean; onClose: () => void; onNavigate: ReturnType<typeof useNavigate> }) {
  const { data: detail, isLoading, isError, refetch } = useRequirementDetail(open ? projectId : undefined, open ? requirementId : undefined);
  return (
    <Drawer title={<Space>需求详情 <Text code style={{ fontSize: 12 }}>{requirementId.slice(0, 12)}…</Text></Space>} open={open} onClose={onClose} width={640}>
      {isLoading && <LoadingState tip="加载需求详情…" />}
      {isError && <ErrorState message="加载失败" onRetry={() => refetch()} />}
      {detail && (
        <>
          <Descriptions column={1} size="small" bordered style={{ marginBottom: 16 }}>
            <Descriptions.Item label="Requirement ID"><Text code copyable>{detail.id}</Text></Descriptions.Item>
            <Descriptions.Item label="标题">{detail.title || '(无标题)'}</Descriptions.Item>
            <Descriptions.Item label="类型">{detail.requirement_type ? label.requirementType(detail.requirement_type) : '—'}</Descriptions.Item>
            <Descriptions.Item label="状态"><Tag style={{ backgroundColor: getStatusStyle(detail.status).bg, color: getStatusStyle(detail.status).color, border: 'none' }}>{getStatusStyle(detail.status).label}</Tag></Descriptions.Item>
            <Descriptions.Item label="当前版本">v{detail.current_version}</Descriptions.Item>
            <Descriptions.Item label="风险等级">{detail.risk_level ? <Tag color={detail.risk_level === 'high' || detail.risk_level === 'critical' ? 'error' : detail.risk_level === 'medium' ? 'warning' : 'default'}>{label.risk(detail.risk_level)}</Tag> : '—'}</Descriptions.Item>
            <Descriptions.Item label="置信度">{detail.confidence !== null ? `${(detail.confidence * 100).toFixed(0)}%` : '—'}</Descriptions.Item>
            {detail.description && <Descriptions.Item label="描述">{detail.description}</Descriptions.Item>}
            {detail.user_role && <Descriptions.Item label="用户角色">{detail.user_role}</Descriptions.Item>}
            {detail.scenario && <Descriptions.Item label="场景">{detail.scenario}</Descriptions.Item>}
            {detail.expected_behavior && <Descriptions.Item label="期望行为">{detail.expected_behavior}</Descriptions.Item>}
            <Descriptions.Item label="业务规则">{detail.business_rules.length > 0 ? detail.business_rules.map((r, i) => <Tag key={i}>{r}</Tag>) : '—'}</Descriptions.Item>
            <Descriptions.Item label="验收标准">{detail.acceptance_criteria.length > 0 ? detail.acceptance_criteria.map((a, i) => <div key={i}>• {a}</div>) : '—'}</Descriptions.Item>
            <Descriptions.Item label="创建时间">{detail.created_at ? dayjs(detail.created_at).format('YYYY-MM-DD HH:mm') : '—'}</Descriptions.Item>
          </Descriptions>
          {detail.evidence.length > 0 && (
            <>
              <Divider />
              <h4 style={{ marginBottom: 8, fontSize: 14 }}>Evidence ({detail.evidence.length})</h4>
              {detail.evidence.map((ev: EvidenceSummary) => (
                <div key={ev.evidence_id} style={{ marginBottom: 8, padding: '8px 12px', backgroundColor: 'var(--rp-secondary-purple-bg)', borderRadius: 6, fontSize: 12 }}>
                  <div style={{ color: 'var(--rp-hint)', marginBottom: 4 }}>{ev.reference} · {ev.relation}</div>
                  <div>{ev.text_snippet}</div>
                </div>
              ))}
            </>
          )}
          <Divider />
          <Button onClick={() => { onClose(); onNavigate('/work-orders'); }}>查看来源工作单</Button>
        </>
      )}
    </Drawer>
  );
}
