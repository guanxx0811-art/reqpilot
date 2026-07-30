import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Descriptions, Tag, Table, Typography, Button, Space } from 'antd';
import { ArrowLeftOutlined, HistoryOutlined } from '@ant-design/icons';
import { useProjectContext } from '@/features/projects/context';
import { useRequirementDetail, useRequirementVersions, useRequirementVersionDetail } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { label } from '@/lib/labels';
import { getStatusStyle } from '@/lib/statusStyles';
import type { RequirementVersionSummary, EvidenceSummary } from '../schemas';
import dayjs from 'dayjs';

const { Text, Title } = Typography;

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
    <div style={{ maxWidth: 1200, margin: '0 auto', width: '100%' }}>
      <RequirementDetailContent
        projectId={projectId}
        requirementId={requirementId}
        onBack={() => navigate('/requirements')}
        onNavigate={navigate}
      />
    </div>
  );
}

function RequirementDetailContent({
  projectId,
  requirementId,
  onBack,
  onNavigate,
}: {
  projectId: string;
  requirementId: string;
  onBack: () => void;
  onNavigate: ReturnType<typeof useNavigate>;
}) {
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
      <div style={{ marginBottom: 16 }}>
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
          返回需求登记表
        </Button>
      </div>
      <PageHeader
        title={detail.title ?? '需求详情'}
        description={`${requirementId.slice(0, 12)}…  ·  ${getStatusStyle(detail.status).label}`}
      />

      {/* ── 当前状态摘要 ── */}
      <Section title="当前状态摘要">
        <Descriptions column={4} size="small" bordered>
          <Descriptions.Item label="Requirement ID">
            <Text code copyable={{ text: detail.id }}>
              {detail.id.slice(0, 12)}…
            </Text>
          </Descriptions.Item>
          <Descriptions.Item label="当前状态">
            <StatusTag value={detail.status} />
          </Descriptions.Item>
          <Descriptions.Item label="当前有效版本">
            <Tag color="blue">v{detail.current_effective_version ?? detail.current_version}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="最新版本">
            <Tag>v{detail.latest_version}</Tag>
            {detail.latest_version !== detail.current_version && (
              <Text type="secondary" style={{ marginLeft: 4, fontSize: 12 }}>
                (有新版本)
              </Text>
            )}
          </Descriptions.Item>
          <Descriptions.Item label="版本总数">{detail.total_versions}</Descriptions.Item>
          <Descriptions.Item label="来源工作单">
            {detail.source_work_order ? (
              <Button
                type="link"
                size="small"
                onClick={() => onNavigate(`/work-orders/${detail.source_work_order!.work_order_id}`)}
              >
                {detail.source_work_order.work_order_name ?? detail.source_work_order.work_order_id.slice(0, 12)}…
              </Button>
            ) : (
              '—'
            )}
          </Descriptions.Item>
          <Descriptions.Item label="创建时间">
            {detail.created_at ? dayjs(detail.created_at).format('YYYY-MM-DD HH:mm') : '—'}
          </Descriptions.Item>
          <Descriptions.Item label="Origin Key">
            <Text code>{detail.origin_key}</Text>
          </Descriptions.Item>
        </Descriptions>
        {isViewingHistory && (
          <div style={{ marginTop: 8 }}>
            <Tag color="orange">历史版本 v{selectedVersion}，只读</Tag>
          </div>
        )}
      </Section>

      {/* ── 当前有效需求内容 ── */}
      <Section title={isViewingHistory ? `版本 v${selectedVersion} 内容` : '当前有效需求'}>
        <Descriptions column={2} size="small" bordered>
          <Descriptions.Item label="标题" span={2}>
            {displayData.title || '(无标题)'}
          </Descriptions.Item>
          <Descriptions.Item label="类型">
            <Tag>{displayData.requirement_type ? label.requirementType(displayData.requirement_type) : '—'}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="风险等级">
            {displayData.risk_level ? (
              <Tag
                color={
                  displayData.risk_level === 'high' || displayData.risk_level === 'critical'
                    ? 'error'
                    : displayData.risk_level === 'medium'
                      ? 'warning'
                      : 'default'
                }
              >
                {label.risk(displayData.risk_level)}
              </Tag>
            ) : (
              '—'
            )}
          </Descriptions.Item>
          {displayData.description && (
            <Descriptions.Item label="描述" span={2}>
              {displayData.description}
            </Descriptions.Item>
          )}
          {'user_role' in displayData && displayData.user_role && (
            <Descriptions.Item label="用户角色">{displayData.user_role}</Descriptions.Item>
          )}
          {'scenario' in displayData && displayData.scenario && (
            <Descriptions.Item label="场景">{displayData.scenario}</Descriptions.Item>
          )}
          {'expected_behavior' in displayData && displayData.expected_behavior && (
            <Descriptions.Item label="期望行为" span={2}>
              {displayData.expected_behavior}
            </Descriptions.Item>
          )}
          {'confidence' in displayData && displayData.confidence !== null && displayData.confidence !== undefined && (
            <Descriptions.Item label="置信度">
              {(displayData.confidence * 100).toFixed(0)}%
            </Descriptions.Item>
          )}
          <Descriptions.Item label="业务规则" span={2}>
            {displayData.business_rules && displayData.business_rules.length > 0
              ? displayData.business_rules.map((r: string, i: number) => <Tag key={i}>{r}</Tag>)
              : '—'}
          </Descriptions.Item>
          <Descriptions.Item label="验收标准" span={2}>
            {displayData.acceptance_criteria && displayData.acceptance_criteria.length > 0
              ? displayData.acceptance_criteria.map((a: string, i: number) => (
                  <div key={i}>• {a}</div>
                ))
              : '—'}
          </Descriptions.Item>
        </Descriptions>
      </Section>

      {/* ── Evidence ── */}
      {'evidence' in displayData && displayData.evidence && (displayData.evidence as EvidenceSummary[]).length > 0 && (
        <Section title={`Evidence (${(displayData.evidence as EvidenceSummary[]).length})`}>
          {(displayData.evidence as EvidenceSummary[]).map((ev: EvidenceSummary) => (
            <div
              key={ev.evidence_id}
              style={{
                marginBottom: 8,
                padding: '8px 12px',
                backgroundColor: 'var(--rp-secondary-purple-bg, #f9f5ff)',
                borderRadius: 6,
                fontSize: 12,
              }}
            >
              <div style={{ color: 'var(--rp-hint, #98a2b3)', marginBottom: 4 }}>
                {ev.reference} · {ev.relation}
              </div>
              <div>{ev.text_snippet}</div>
            </div>
          ))}
        </Section>
      )}

      {/* ── 版本历史 ── */}
      <Section
        title={
          <Space>
            <HistoryOutlined />
            版本历史
            {vLoading && <Text type="secondary">加载中…</Text>}
          </Space>
        }
      >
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
                width: 80,
                render: (v: number) => <Text strong>V{v}</Text>,
              },
              {
                title: '标题',
                dataIndex: 'title',
                ellipsis: true,
              },
              {
                title: '类型',
                dataIndex: 'requirement_type',
                width: 110,
                render: (v: string | null) => (v ? <Tag>{label.requirementType(v)}</Tag> : '—'),
              },
              {
                title: '标记',
                key: 'tags',
                width: 200,
                render: (_: unknown, r: RequirementVersionSummary) => (
                  <Space size={4} wrap>
                    {r.is_current_effective && <Tag color="blue">当前有效</Tag>}
                    {r.is_latest && <Tag color="green">最新</Tag>}
                    {!r.is_current_effective && r.is_latest && <Tag>仅最新</Tag>}
                  </Space>
                ),
              },
              {
                title: '来源工作单',
                dataIndex: 'source_work_order',
                width: 160,
                render: (wo: RequirementVersionSummary['source_work_order']) =>
                  wo ? (
                    <Button
                      type="link"
                      size="small"
                      onClick={() => onNavigate(`/work-orders/${wo.work_order_id}`)}
                    >
                      {wo.work_order_name ?? wo.work_order_id.slice(0, 12)}…
                    </Button>
                  ) : (
                    '—'
                  ),
              },
              {
                title: '创建时间',
                dataIndex: 'created_at',
                width: 150,
                render: (v: string | null) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—'),
              },
              {
                title: '操作',
                key: 'actions',
                width: 100,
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
      </Section>

      {/* ── 来源追溯 ── */}
      <Section title="来源追溯">
        {detail.source_work_order ? (
          <Descriptions column={2} size="small" bordered>
            <Descriptions.Item label="来源工作单">
              <Button
                type="link"
                onClick={() =>
                  onNavigate(`/work-orders/${detail.source_work_order!.work_order_id}`)
                }
              >
                {detail.source_work_order.work_order_name ??
                  detail.source_work_order.work_order_id.slice(0, 12) + '…'}
              </Button>
            </Descriptions.Item>
            <Descriptions.Item label="工作流版本">
              V{detail.source_work_order.workflow_version ?? '?'}
            </Descriptions.Item>
            <Descriptions.Item label="工作单状态">
              {detail.source_work_order.work_order_status
                ? getStatusStyle(detail.source_work_order.work_order_status).label
                : '—'}
            </Descriptions.Item>
          </Descriptions>
        ) : (
          <Text type="secondary">来源工作单不可用</Text>
        )}
      </Section>
    </>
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

function Section({
  title,
  children,
}: {
  title: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div style={{ marginBottom: 24 }}>
      <div style={{ marginBottom: 12 }}>
        {typeof title === 'string' ? (
          <Title level={5} style={{ margin: 0 }}>
            {title}
          </Title>
        ) : (
          <div style={{ fontSize: 15, fontWeight: 600 }}>{title}</div>
        )}
      </div>
      {children}
    </div>
  );
}
