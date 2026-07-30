import { useState } from 'react';
import { Button, Table, Tag, Input, Select, Drawer, Descriptions, Space, Divider } from 'antd';
import { useNavigate } from 'react-router-dom';
import { useProjectContext } from '@/features/projects/context';
import { useRequirements, useRequirementDetail } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { getStatusStyle } from '@/lib/statusStyles';
import type { RequirementSummary, EvidenceSummary } from '../schemas';
import dayjs from 'dayjs';

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'confirmed', label: '已确认' },
  { value: 'needs_clarification', label: '待澄清' },
  { value: 'superseded', label: '已取代' },
];

const TYPE_OPTIONS = [
  { value: '', label: '全部类型' },
  { value: 'functional', label: '功能' },
  { value: 'business_rule', label: '业务规则' },
  { value: 'permission', label: '权限' },
  { value: 'non_functional', label: '非功能' },
  { value: 'data', label: '数据' },
  { value: 'integration', label: '集成' },
];

export function RequirementRegistryPage() {
  const navigate = useNavigate();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [detailId, setDetailId] = useState<string | null>(null);

  const { data: reqs, isLoading, isError, error, refetch } = useRequirements(projectId, {
    status: statusFilter || undefined,
    requirement_type: typeFilter || undefined,
  });

  const filtered = (reqs ?? []).filter(r => {
    if (!searchText.trim()) return true;
    const q = searchText.trim().toLowerCase();
    return (r.title ?? '').toLowerCase().includes(q) || r.origin_key.toLowerCase().includes(q);
  });

  if (!projectId) {
    return (
      <>
        <PageHeader title="需求登记表" description="正式需求记录" />
        <EmptyState title="尚未选择项目" description="请先在项目中心选择一个项目。" />
      </>
    );
  }

  if (isError) {
    return (
      <>
        <PageHeader title="需求登记表" description="正式需求记录" />
        <ErrorState message={error instanceof Error ? error.message : '无法加载需求列表'} onRetry={() => refetch()} />
      </>
    );
  }

  if (isLoading) {
    return (
      <>
        <PageHeader title="需求登记表" description="正式需求记录" />
        <LoadingState tip="加载需求列表…" />
      </>
    );
  }

  const columns = [
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true, render: (v: string | null) => v || '(无标题)' },
    {
      title: '类型', dataIndex: 'requirement_type', key: 'type', width: 100,
      render: (v: string | null) => v ? <Tag>{v}</Tag> : '—',
    },
    { title: '当前版本', dataIndex: 'current_version', key: 'version', width: 80, render: (v: number) => `v${v}` },
    {
      title: '状态', dataIndex: 'status', key: 'status', width: 100,
      render: (s: string) => {
        const style = getStatusStyle(s);
        return <Tag style={{ backgroundColor: style.bg, color: style.color, border: 'none' }}>{style.label}</Tag>;
      },
    },
    {
      title: '风险', dataIndex: 'risk_level', key: 'risk', width: 80,
      render: (v: string | null) => v ? <Tag style={{ backgroundColor: getStatusStyle(v).bg, color: getStatusStyle(v).color, border: 'none' }}>{getStatusStyle(v).label}</Tag> : '—',
    },
    { title: '创建时间', dataIndex: 'created_at', key: 'created_at', width: 160, render: (v: string | null) => v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—' },
    {
      title: '操作', key: 'actions', width: 80,
      render: (_: unknown, record: RequirementSummary) => (
        <Button type="link" size="small" onClick={() => setDetailId(record.id)}>详情</Button>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader
        title="需求登记表"
        description={`当前项目：${currentProject.name}  |  正式需求 ${reqs?.length ?? 0} 条`}
      />

      <div style={{ display: 'flex', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <Input placeholder="搜索标题…" value={searchText} onChange={e => setSearchText(e.target.value)} allowClear style={{ width: 280 }} />
        <Select value={statusFilter} onChange={setStatusFilter} options={STATUS_OPTIONS} style={{ width: 120 }} />
        <Select value={typeFilter} onChange={setTypeFilter} options={TYPE_OPTIONS} style={{ width: 120 }} />
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>共 {filtered.length} 条</span>
      </div>

      {!reqs || reqs.length === 0 ? (
        <EmptyState title="暂无正式需求" description="完成人工审核后，需求将自动记入此登记表。" />
      ) : filtered.length === 0 ? (
        <EmptyState title="没有匹配的需求" description="尝试调整搜索或筛选条件。" />
      ) : (
        <Table dataSource={filtered} columns={columns} rowKey="id" size="middle" pagination={{ pageSize: 20, showTotal: t => `共 ${t} 条` }} />
      )}

      {detailId && <RequirementDetailDrawer projectId={projectId} requirementId={detailId} open={!!detailId} onClose={() => setDetailId(null)} onNavigate={navigate} />}
    </div>
  );
}

// ── Requirement Detail Drawer ──
function RequirementDetailDrawer({
  projectId, requirementId, open, onClose, onNavigate,
}: {
  projectId: string; requirementId: string; open: boolean; onClose: () => void;
  onNavigate: ReturnType<typeof useNavigate>;
}) {
  const { data: detail, isLoading, isError, refetch } = useRequirementDetail(open ? projectId : undefined, open ? requirementId : undefined);

  return (
    <Drawer title="需求详情" open={open} onClose={onClose} width={640}>
      {isLoading && <LoadingState tip="加载需求详情…" />}
      {isError && <ErrorState message="加载失败" onRetry={() => refetch()} />}
      {detail && (
        <>
          <Descriptions column={1} size="small" bordered style={{ marginBottom: 16 }}>
            <Descriptions.Item label="标题">{detail.title || '(无标题)'}</Descriptions.Item>
            <Descriptions.Item label="类型">{detail.requirement_type || '—'}</Descriptions.Item>
            <Descriptions.Item label="状态">
              <Tag style={{ backgroundColor: getStatusStyle(detail.status).bg, color: getStatusStyle(detail.status).color, border: 'none' }}>{getStatusStyle(detail.status).label}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="当前版本">v{detail.current_version}</Descriptions.Item>
            <Descriptions.Item label="风险等级">{detail.risk_level ? <Tag>{detail.risk_level}</Tag> : '—'}</Descriptions.Item>
            <Descriptions.Item label="置信度">{detail.confidence !== null ? `${(detail.confidence * 100).toFixed(0)}%` : '—'}</Descriptions.Item>
            {detail.description && <Descriptions.Item label="描述">{detail.description}</Descriptions.Item>}
            {detail.user_role && <Descriptions.Item label="用户角色">{detail.user_role}</Descriptions.Item>}
            {detail.scenario && <Descriptions.Item label="场景">{detail.scenario}</Descriptions.Item>}
            {detail.expected_behavior && <Descriptions.Item label="期望行为">{detail.expected_behavior}</Descriptions.Item>}
            <Descriptions.Item label="业务规则">
              {detail.business_rules.length > 0 ? detail.business_rules.map((r, i) => <Tag key={i}>{r}</Tag>) : '—'}
            </Descriptions.Item>
            <Descriptions.Item label="验收标准">
              {detail.acceptance_criteria.length > 0 ? detail.acceptance_criteria.map((a, i) => <div key={i}>• {a}</div>) : '—'}
            </Descriptions.Item>
            <Descriptions.Item label="创建时间">{detail.created_at ? dayjs(detail.created_at).format('YYYY-MM-DD HH:mm') : '—'}</Descriptions.Item>
          </Descriptions>

          {/* Evidence */}
          {detail.evidence.length > 0 && (
            <>
              <Divider />
              <h4 style={{ marginBottom: 8, color: 'var(--rp-title)', fontSize: 14 }}>Evidence ({detail.evidence.length})</h4>
              {detail.evidence.map((ev: EvidenceSummary) => (
                <div key={ev.evidence_id} style={{ marginBottom: 8, padding: '8px 12px', backgroundColor: 'var(--rp-secondary-purple-bg)', borderRadius: 6, fontSize: 12 }}>
                  <div style={{ color: 'var(--rp-hint)', marginBottom: 4 }}>{ev.reference} · {ev.relation}</div>
                  <div>{ev.text_snippet}</div>
                </div>
              ))}
            </>
          )}

          <Divider />
          <Space>
            <Button onClick={() => { onClose(); onNavigate('/work-orders'); }}>查看来源工作单</Button>
          </Space>
        </>
      )}
    </Drawer>
  );
}
