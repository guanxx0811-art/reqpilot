import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Tag, Table, Typography, Button, Space } from 'antd';
import { ArrowLeftOutlined, HistoryOutlined } from '@ant-design/icons';
import { useProjectContext } from '@/features/projects/context';
import { useRequirementDetail, useRequirementVersions, useRequirementVersionDetail } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { label } from '@/lib/labels';
import { getStatusStyle } from '@/lib/statusStyles';
import type { RequirementVersionSummary, EvidenceSummary } from '../schemas';
import dayjs from 'dayjs';

const { Text } = Typography;

// ── section style tokens ──
const SECTION_GAP = 24;
const SECTION_HEADER_BG = '#F8F6FF';
const SECTION_HEADER_PADDING = '10px 16px';
const SECTION_HEADER_RADIUS = '6px 6px 0 0';
const SECTION_BODY_PADDING = '16px';

const FIELD_LABEL_COLOR = '#6B7280';
const FIELD_VALUE_COLOR = '#1F2937';
const LINE_HEIGHT = 1.6;

const DEF_ROW_LABEL_WIDTH = 110;
const DEF_ROW_PY = 15;
const DEF_ROW_BORDER = '1px solid #EAECF0';

function navigateToWorkOrder(
  navigate: ReturnType<typeof useNavigate>,
  workOrderId: string,
  requirementId: string,
  selectedVersion: number | null,
) {
  navigate(`/work-orders/${workOrderId}`, {
    state: {
      returnTo: `/requirements/${requirementId}`,
      returnLabel: '返回需求详情',
      requirementId,
      requirementVersionId: selectedVersion ?? undefined,
    },
  });
}

export function RequirementDetailPage() {
  const { requirementId } = useParams<{ requirementId: string }>();
  const navigate = useNavigate();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  if (!projectId) {
    return <EmptyState title="尚未选择项目" />;
  }
  if (!requirementId) {
    return <EmptyState title="缺少 Requirement ID" />;
  }

  return (
    <div style={{ maxWidth: 960, margin: '0 auto', width: '100%' }}>
      <RequirementDetailContent
        projectId={projectId}
        requirementId={requirementId}
        onBack={() => navigate('/requirements')}
      />
    </div>
  );
}

function RequirementDetailContent({
  projectId,
  requirementId,
  onBack,
}: {
  projectId: string;
  requirementId: string;
  onBack: () => void;
}) {
  const navigate = useNavigate();
  const { data: detail, isLoading, isError, refetch } = useRequirementDetail(projectId, requirementId);
  const { data: versions, isLoading: vLoading } = useRequirementVersions(projectId, requirementId);

  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const { data: versionDetail } = useRequirementVersionDetail(
    projectId,
    requirementId,
    selectedVersion ?? undefined,
  );

  if (isLoading) return <LoadingState tip="加载需求详情…" />;
  if (isError) return <ErrorState message="无法加载需求详情" onRetry={() => refetch()} />;
  if (!detail) return <EmptyState title="需求不存在" />;

  const displayData = selectedVersion && versionDetail ? versionDetail : detail;
  const isViewingHistory = !!selectedVersion;

  return (
    <>
      {/* ── back ── */}
      <div style={{ marginBottom: 16 }}>
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
          返回需求登记表
        </Button>
      </div>

      {/* ── page title ── */}
      <div style={{ marginBottom: 20 }}>
        <h2 style={{ margin: 0, color: 'var(--rp-title, #1F2937)', fontWeight: 600, fontSize: 20 }}>
          {detail.title ?? '需求详情'}
        </h2>
        <Space size={8} style={{ marginTop: 4 }}>
          <Text code style={{ fontSize: 12 }}>{requirementId.slice(0, 12)}…</Text>
          <StatusTag value={detail.status} />
          {isViewingHistory && <Tag color="orange">历史版本 v{selectedVersion}，只读</Tag>}
        </Space>
      </div>

      {/* ── 1. 当前状态摘要 ── */}
      <SectionHeader title="当前状态摘要" />
      <SectionBody>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 12 }}>
          <Field label="Requirement ID">
            <Text code copyable={{ text: detail.id }} style={{ fontSize: 12 }}>
              {detail.id.slice(0, 12)}…
            </Text>
          </Field>
          <Field label="当前状态">
            <StatusTag value={detail.status} />
          </Field>
          <Field label="当前有效版本">
            <Tag color="blue">v{detail.current_effective_version ?? detail.current_version}</Tag>
          </Field>
          <Field label="最新版本">
            <Tag>v{detail.latest_version}</Tag>
            {detail.latest_version !== detail.current_version && (
              <Text type="secondary" style={{ marginLeft: 4, fontSize: 12 }}>(有新版本)</Text>
            )}
          </Field>
          <Field label="版本总数">{detail.total_versions}</Field>
          <Field label="来源工作单">
            {detail.source_work_order ? (
              <Button
                type="link"
                size="small"
                style={{ padding: 0 }}
                onClick={() =>
                  navigateToWorkOrder(navigate, detail.source_work_order!.work_order_id, requirementId, selectedVersion)
                }
              >
                {detail.source_work_order.work_order_name ??
                  detail.source_work_order.work_order_id.slice(0, 12) + '…'}
              </Button>
            ) : (
              <span style={{ color: FIELD_VALUE_COLOR }}>—</span>
            )}
          </Field>
          <Field label="创建时间">
            {detail.created_at ? dayjs(detail.created_at).format('YYYY-MM-DD HH:mm') : '—'}
          </Field>
          <Field label="Origin Key">
            <Text code style={{ fontSize: 12 }}>{detail.origin_key}</Text>
          </Field>
        </div>
      </SectionBody>

      {/* ── 2. 当前有效需求 ── */}
      <SectionHeader title={isViewingHistory ? `版本 v${selectedVersion} 内容` : '当前有效需求'} />
      <SectionBody>
        {/* ── 组 1: 基础信息 ── */}
        <GroupTitle first>基础信息</GroupTitle>
        <DefRow label="标题" lastInGroup>
          {displayData.title || '—'}
        </DefRow>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 28, paddingBlock: DEF_ROW_PY, borderBottom: DEF_ROW_BORDER }}>
          <InlineMeta label="类型">
            <Tag>{displayData.requirement_type ? label.requirementType(displayData.requirement_type) : '—'}</Tag>
          </InlineMeta>
          <InlineMeta label="风险等级">
            {displayData.risk_level ? (
              <Tag color={
                displayData.risk_level === 'high' || displayData.risk_level === 'critical'
                  ? 'error' : displayData.risk_level === 'medium' ? 'warning' : 'default'
              }>{label.risk(displayData.risk_level)}</Tag>
            ) : <span style={{ color: '#9CA3AF' }}>—</span>}
          </InlineMeta>
          {'confidence' in displayData && displayData.confidence !== null && displayData.confidence !== undefined && (
            <InlineMeta label="置信度">
              <span style={{ color: FIELD_VALUE_COLOR }}>{(displayData.confidence * 100).toFixed(0)}%</span>
            </InlineMeta>
          )}
        </div>

        {/* ── 组 2: 需求上下文 ── */}
        <GroupTitle>需求上下文</GroupTitle>
        <DefRow label="描述" value={extractStr(displayData, 'description')} />
        <DefRow label="用户角色" value={extractStr(displayData, 'user_role')} />
        <DefRow label="场景" value={extractStr(displayData, 'scenario')} />
        <DefRow label="期望行为" value={extractStr(displayData, 'expected_behavior')} lastInGroup />

        {/* ── 组 3: 规则与验收 ── */}
        <GroupTitle>规则与验收</GroupTitle>
        <DefRow
          label="业务规则"
          list={displayData.business_rules && displayData.business_rules.length > 0 ? displayData.business_rules : undefined}
        />
        <DefRow
          label="验收标准"
          list={displayData.acceptance_criteria && displayData.acceptance_criteria.length > 0 ? displayData.acceptance_criteria : undefined}
          lastInGroup
        />
      </SectionBody>

      {/* ── Evidence ── */}
      {'evidence' in displayData && displayData.evidence && (displayData.evidence as EvidenceSummary[]).length > 0 && (
        <>
          <SectionHeader title={`Evidence（${(displayData.evidence as EvidenceSummary[]).length}）`} />
          <SectionBody>
            {(displayData.evidence as EvidenceSummary[]).map((ev: EvidenceSummary) => (
              <div
                key={ev.evidence_id}
                style={{
                  marginBottom: 8,
                  padding: '8px 12px',
                  backgroundColor: '#F8F6FF',
                  borderRadius: 6,
                  fontSize: 12,
                }}
              >
                <div style={{ color: '#98A2B3', marginBottom: 4 }}>
                  {ev.reference} · {ev.relation}
                </div>
                <div style={{ color: FIELD_VALUE_COLOR }}>{ev.text_snippet}</div>
              </div>
            ))}
          </SectionBody>
        </>
      )}

      {/* ── 3. 版本历史 ── */}
      <SectionHeader
        title={
          <Space>
            <HistoryOutlined />
            版本历史
            {vLoading && <Text type="secondary" style={{ fontSize: 12 }}>加载中…</Text>}
          </Space>
        }
      />
      <SectionBody>
        {!versions || versions.length === 0 ? (
          <Text type="secondary">暂无版本历史</Text>
        ) : (
          <Table<RequirementVersionSummary>
            dataSource={versions}
            rowKey="version_number"
            size="small"
            pagination={false}
            columns={[
              {
                title: '版本',
                dataIndex: 'version_number',
                width: 70,
                render: (v: number) => <Text strong>V{v}</Text>,
              },
              {
                title: '标题',
                dataIndex: 'title',
                ellipsis: true,
                render: (v: string) => <span style={{ color: FIELD_VALUE_COLOR }}>{v}</span>,
              },
              {
                title: '类型',
                dataIndex: 'requirement_type',
                width: 100,
                render: (v: string | null) => (v ? <Tag>{label.requirementType(v)}</Tag> : '—'),
              },
              {
                title: '标记',
                key: 'tags',
                width: 170,
                render: (_: unknown, r: RequirementVersionSummary) => (
                  <Space size={4} wrap>
                    {r.is_current_effective && <Tag color="blue">当前有效</Tag>}
                    {r.is_latest && <Tag color="green">最新</Tag>}
                    {!r.is_current_effective && !r.is_latest && (
                      <Tag color="default">历史版本</Tag>
                    )}
                  </Space>
                ),
              },
              {
                title: '来源工作单',
                dataIndex: 'source_work_order',
                width: 150,
                render: (wo: RequirementVersionSummary['source_work_order']) =>
                  wo ? (
                    <Button
                      type="link"
                      size="small"
                      style={{ padding: 0 }}
                      onClick={() =>
                        navigateToWorkOrder(navigate, wo.work_order_id, requirementId, selectedVersion)
                      }
                    >
                      {wo.work_order_name ?? wo.work_order_id.slice(0, 12)}…
                    </Button>
                  ) : (
                    <span style={{ color: '#9CA3AF' }}>—</span>
                  ),
              },
              {
                title: '创建时间',
                dataIndex: 'created_at',
                width: 140,
                render: (v: string | null) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—'),
              },
              {
                title: '操作',
                key: 'actions',
                width: 90,
                render: (_: unknown, r: RequirementVersionSummary) => (
                  <Button
                    type="link"
                    size="small"
                    onClick={() =>
                      setSelectedVersion(
                        selectedVersion === r.version_number ? null : r.version_number,
                      )
                    }
                  >
                    {selectedVersion === r.version_number ? '返回当前' : '查看版本'}
                  </Button>
                ),
              },
            ]}
          />
        )}
      </SectionBody>

      {/* ── 4. 来源追溯 ── */}
      <SectionHeader title="来源追溯" />
      <SectionBody>
        {detail.source_work_order ? (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: 12 }}>
            <Field label="来源工作单">
              <Button
                type="link"
                size="small"
                style={{ padding: 0 }}
                onClick={() =>
                  navigateToWorkOrder(navigate, detail.source_work_order!.work_order_id, requirementId, selectedVersion)
                }
              >
                {detail.source_work_order.work_order_name ??
                  detail.source_work_order.work_order_id.slice(0, 12) + '…'}
              </Button>
            </Field>
            <Field label="工作流版本">
              V{detail.source_work_order.workflow_version ?? '?'}
            </Field>
            <Field label="工作单状态">
              {detail.source_work_order.work_order_status
                ? label.workOrderStatus(detail.source_work_order.work_order_status)
                : '—'}
            </Field>
          </div>
        ) : (
          <Text type="secondary">来源工作单不可用</Text>
        )}
      </SectionBody>
    </>
  );
}

// ── helpers ──

function extractStr(data: unknown, key: string): string | null | undefined {
  if (data && typeof data === 'object' && key in data) {
    const v = (data as Record<string, unknown>)[key];
    return typeof v === 'string' ? v : null;
  }
  return undefined;
}

// ── layout primitives ──

function SectionHeader({ title }: { title: React.ReactNode }) {
  return (
    <div
      style={{
        backgroundColor: SECTION_HEADER_BG,
        padding: SECTION_HEADER_PADDING,
        borderRadius: SECTION_HEADER_RADIUS,
        marginBottom: 0,
      }}
    >
      {typeof title === 'string' ? (
        <span style={{ fontWeight: 600, fontSize: 14, color: '#374151' }}>{title}</span>
      ) : (
        title
      )}
    </div>
  );
}

function SectionBody({ children }: { children: React.ReactNode }) {
  return (
    <div
      style={{
        padding: SECTION_BODY_PADDING,
        marginBottom: SECTION_GAP,
        backgroundColor: '#FFFFFF',
        border: '1px solid #F0EDF6',
        borderTop: 'none',
        borderRadius: '0 0 6px 6px',
      }}
    >
      {children}
    </div>
  );
}

function GroupTitle({ children, first }: { children: React.ReactNode; first?: boolean }) {
  return (
    <div
      style={{
        fontWeight: 600,
        fontSize: 14,
        color: '#374151',
        marginBottom: 6,
        marginTop: first ? 0 : 20,
        paddingTop: first ? 0 : 20,
        borderTop: first ? 'none' : '1px solid #F0EDF6',
      }}
    >
      {children}
    </div>
  );
}

function DefRow({
  label,
  value,
  list,
  lastInGroup,
  children,
}: {
  label: string;
  value?: string | null;
  list?: string[];
  lastInGroup?: boolean;
  children?: React.ReactNode;
}) {
  const hasValue = value && value.trim();
  const hasList = list && list.length > 0;
  const hasChildren = children !== undefined;
  const isEmpty = !hasValue && !hasList && !hasChildren;
  const borderBottom = lastInGroup ? 'none' : DEF_ROW_BORDER;

  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: `${DEF_ROW_LABEL_WIDTH}px minmax(0, 1fr)`,
        gap: 12,
        alignItems: hasList ? 'flex-start' : 'baseline',
        paddingBlock: DEF_ROW_PY,
        borderBottom,
      }}
    >
      <div style={{ color: FIELD_LABEL_COLOR, fontSize: 13 }}>{label}</div>
      <div style={{ color: isEmpty ? '#9CA3AF' : FIELD_VALUE_COLOR, fontSize: 14, lineHeight: LINE_HEIGHT }}>
        {isEmpty && '—'}
        {hasChildren && children}
        {!hasChildren && hasValue && (
          <span style={{ whiteSpace: 'pre-wrap' }}>{value}</span>
        )}
        {!hasChildren && hasList && (
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            {list!.map((item, i) => (
              <li key={i} style={{ marginBottom: 5 }}>{item}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function InlineMeta({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <span style={{ color: FIELD_LABEL_COLOR, fontSize: 13 }}>{label}</span>
      <span>{children}</span>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div style={{ color: FIELD_LABEL_COLOR, fontSize: 12, marginBottom: 2 }}>{label}</div>
      <div style={{ color: FIELD_VALUE_COLOR, fontSize: 14 }}>{children}</div>
    </div>
  );
}

function StatusTag({ value }: { value: string }) {
  const style = getStatusStyle(value);
  return (
    <Tag style={{ backgroundColor: style.bg, color: style.color, border: 'none' }}>
      {style.label}
    </Tag>
  );
}
