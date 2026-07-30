import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Button,
  Steps,
  Form,
  Input,
  Card,
  Tag,
  Space,
  Table,
  Alert,
  Divider,
  Descriptions,
  App,
  Spin,
} from 'antd';
import {
  SaveOutlined,
  ThunderboltOutlined,
  EditOutlined,
  SendOutlined,
  ArrowLeftOutlined,
} from '@ant-design/icons';
import { useProjectContext } from '@/features/projects/context';
import { useWorkOrder, useSaveDocumentPreparation, useStartAIReview, useAIReviews, useAIReviewDetail, useUpdateAIResults, useSubmitForHumanReview } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { ErrorState } from '@/components/ErrorState';
import { EmptyState } from '@/components/EmptyState';
import { StatusTag } from '@/components/StatusTag';
import { getStatusStyle } from '@/lib/statusStyles';
import type { AIReviewDetail, RequirementResult } from '../schemas';

const PHASE_LABELS: Record<string, string> = {
  document_preparation: '文档准备',
  ai_review: 'AI 需求评审',
  human_review: '人工审核',
  requirement_registry: '记入需求登记表',
};

const PHASE_ORDER = ['document_preparation', 'ai_review', 'human_review', 'requirement_registry'];

export function WorkOrderDetailPage() {
  const { workOrderId } = useParams<{ workOrderId: string }>();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  const { data: wo, isLoading, isError, error, refetch } = useWorkOrder(projectId, workOrderId);

  // Document preparation form state
  const [editMode, setEditMode] = useState(false);
  const [formValues, setFormValues] = useState({
    name: '',
    original_requirement: '',
    user_business_version: '',
    background: '',
    ai_review_goal: '',
  });

  const saveMutation = useSaveDocumentPreparation(projectId ?? '', workOrderId ?? '');
  const startMutation = useStartAIReview(projectId ?? '', workOrderId ?? '');
  const submitMutation = useSubmitForHumanReview(projectId ?? '', workOrderId ?? '');

  const { data: aiReviews } = useAIReviews(projectId, workOrderId);
  const currentReview = aiReviews?.find((r) => r.is_current);
  const { data: reviewDetail, isLoading: detailLoading } = useAIReviewDetail(
    projectId,
    workOrderId,
    currentReview?.review_run_id,
  );

  // Polling: refetch wo when ai_review is in progress
  useEffect(() => {
    if (!wo) return;
    if (wo.phase === 'ai_review' && (wo.status === 'running' || wo.status === 'queued')) {
      const interval = setInterval(() => refetch(), 3000);
      return () => clearInterval(interval);
    }
  }, [wo, refetch]);

  // Init form values from work order
  useEffect(() => {
    if (wo) {
      setFormValues({
        name: wo.name ?? '',
        original_requirement: wo.original_requirement ?? '',
        user_business_version: wo.user_business_version ?? '',
        background: wo.background ?? '',
        ai_review_goal: wo.ai_review_goal ?? '',
      });
    }
  }, [wo]);

  if (!projectId || !workOrderId) {
    return <ErrorState message="缺少项目或工作单参数" />;
  }

  if (isLoading) return <LoadingState tip="加载工作单详情…" fullPage />;
  if (isError) {
    return (
      <ErrorState
        message={error instanceof Error ? error.message : '无法加载工作单'}
        onRetry={() => refetch()}
      />
    );
  }
  if (!wo) return <EmptyState title="工作单不存在" />;

  const currentStep = PHASE_ORDER.indexOf(wo.phase);

  const handleSave = async () => {
    if (!formValues.name.trim() || !formValues.original_requirement.trim()) {
      message.warning('名称和原始需求不能为空');
      return;
    }
    try {
      await saveMutation.mutateAsync({
        name: formValues.name,
        original_requirement: formValues.original_requirement,
        user_business_version: formValues.user_business_version || undefined,
        background: formValues.background || undefined,
        ai_review_goal: formValues.ai_review_goal || undefined,
      });
      message.success('保存成功');
      setEditMode(false);
    } catch {
      message.error('保存失败，请重试');
    }
  };

  const handleStartReview = async () => {
    // Save first
    if (editMode) {
      try {
        await saveMutation.mutateAsync({
          name: formValues.name,
          original_requirement: formValues.original_requirement,
          user_business_version: formValues.user_business_version || undefined,
          background: formValues.background || undefined,
          ai_review_goal: formValues.ai_review_goal || undefined,
        });
        setEditMode(false);
      } catch {
        message.error('保存失败，无法开始评审');
        return;
      }
    }
    try {
      const result = await startMutation.mutateAsync();
      message.success(`AI 评审已启动，正在分析 ${result.requirements_count} 条候选需求`);
      refetch();
    } catch {
      message.error('启动 AI 评审失败');
    }
  };

  const handleSubmitHuman = async () => {
    try {
      await submitMutation.mutateAsync();
      message.success('已提交人工审核');
      refetch();
    } catch {
      message.error('提交失败，请重试');
    }
  };

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      {/* Back + Header */}
      <div style={{ marginBottom: 20 }}>
        <Button
          type="text"
          icon={<ArrowLeftOutlined />}
          onClick={() => navigate('/work-orders')}
          style={{ padding: 0, marginBottom: 8 }}
        >
          返回工作单列表
        </Button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <h2 style={{ margin: 0, color: 'var(--rp-title)', fontWeight: 600, fontSize: 22 }}>
            {wo.name}
          </h2>
          <StatusTag status={wo.status} />
        </div>
      </div>

      {/* Stepper */}
      <Steps
        current={currentStep}
        items={PHASE_ORDER.map((phase, i) => ({
          title: PHASE_LABELS[phase],
          status: i < currentStep ? 'finish' : i === currentStep ? 'process' : 'wait',
        }))}
        style={{ marginBottom: 24 }}
      />

      {/* Phase 1: Document Preparation */}
      {wo.phase === 'document_preparation' && (
        <Card title="阶段一：文档准备" styles={{ body: { padding: 20 } }}>
          {editMode ? (
            <Form layout="vertical">
              <Form.Item label="工作单名称" required>
                <Input
                  value={formValues.name}
                  onChange={(e) => setFormValues((v) => ({ ...v, name: e.target.value }))}
                  maxLength={200}
                />
              </Form.Item>
              <Form.Item label="原始需求" required>
                <Input.TextArea
                  value={formValues.original_requirement}
                  onChange={(e) => setFormValues((v) => ({ ...v, original_requirement: e.target.value }))}
                  rows={4}
                />
              </Form.Item>
              <Form.Item label="用户业务版本">
                <Input
                  value={formValues.user_business_version}
                  onChange={(e) =>
                    setFormValues((v) => ({ ...v, user_business_version: e.target.value }))
                  }
                  placeholder="如：V1.2"
                  maxLength={100}
                />
              </Form.Item>
              <Form.Item label="需求背景">
                <Input.TextArea
                  value={formValues.background}
                  onChange={(e) => setFormValues((v) => ({ ...v, background: e.target.value }))}
                  rows={3}
                  placeholder="描述需求背景…"
                />
              </Form.Item>
              <Form.Item label="AI 评审目标">
                <Input.TextArea
                  value={formValues.ai_review_goal}
                  onChange={(e) => setFormValues((v) => ({ ...v, ai_review_goal: e.target.value }))}
                  rows={2}
                  placeholder="AI 评审的期望目标…"
                />
              </Form.Item>
              <Space>
                <Button
                  type="primary"
                  icon={<SaveOutlined />}
                  onClick={handleSave}
                  loading={saveMutation.isPending}
                >
                  保存
                </Button>
                <Button onClick={() => setEditMode(false)}>取消</Button>
              </Space>
            </Form>
          ) : (
            <>
              <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
                <Descriptions.Item label="名称">{wo.name}</Descriptions.Item>
                {wo.user_business_version && (
                  <Descriptions.Item label="业务版本">{wo.user_business_version}</Descriptions.Item>
                )}
                <Descriptions.Item label="原始需求">
                  <pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>
                    {wo.original_requirement}
                  </pre>
                </Descriptions.Item>
                {wo.background && (
                  <Descriptions.Item label="需求背景">{wo.background}</Descriptions.Item>
                )}
                {wo.ai_review_goal && (
                  <Descriptions.Item label="AI 评审目标">{wo.ai_review_goal}</Descriptions.Item>
                )}
              </Descriptions>
              <Space>
                <Button icon={<EditOutlined />} onClick={() => setEditMode(true)}>
                  编辑
                </Button>
                <Button
                  type="primary"
                  icon={<ThunderboltOutlined />}
                  onClick={handleStartReview}
                  loading={startMutation.isPending}
                >
                  提交并开始 AI 评审
                </Button>
              </Space>
            </>
          )}
        </Card>
      )}

      {/* Phase 2: AI Review */}
      {wo.phase === 'ai_review' && (
        <Card title="阶段二：AI 需求评审" styles={{ body: { padding: 20 } }}>
          {/* Read-only doc prep */}
          <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
            <Descriptions.Item label="原始需求">
              <pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>
                {wo.original_requirement}
              </pre>
            </Descriptions.Item>
            {wo.background && (
              <Descriptions.Item label="需求背景">{wo.background}</Descriptions.Item>
            )}
          </Descriptions>

          <Divider />

          {/* AI Review Status */}
          {wo.status === 'queued' || wo.status === 'running' ? (
            <div style={{ textAlign: 'center', padding: '40px 0' }}>
              <Spin size="large" tip={wo.status === 'queued' ? '排队中…' : 'AI 正在分析需求…'}>
                <div style={{ padding: 30 }} />
              </Spin>
              <p style={{ color: 'var(--rp-secondary)', marginTop: 12 }}>
                {wo.status === 'queued' ? 'AI 评审正在队列中等待执行' : '正在分析文档并提取需求候选'}
              </p>
            </div>
          ) : wo.status === 'failed' ? (
            <Alert type="error" message="AI 评审执行失败" description="请查看错误日志或重试" showIcon />
          ) : wo.status === 'completed' ? (
            /* Show UI for completed review - reuse for when phase 3 but showing past review */
            <div>
              <Alert
                message="AI 评审已完成"
                description="以下为 AI 生成的候选需求。您可以编辑后提交人工审核或重新发起评审。"
                type="success"
                showIcon
                style={{ marginBottom: 16 }}
              />

              {detailLoading ? (
                <LoadingState tip="加载评审详情…" />
              ) : reviewDetail ? (
                <RequirementResultsDisplay
                  reviewDetail={reviewDetail}
                  projectId={projectId}
                  workOrderId={workOrderId}
                />
              ) : (
                <EmptyState title="无法加载评审详情" description="请刷新重试" />
              )}

              <Divider />
              <Space>
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  onClick={handleSubmitHuman}
                  loading={submitMutation.isPending}
                >
                  提交人工审核
                </Button>
              </Space>
            </div>
          ) : (
            /* Draft state - phase is ai_review but not yet started */
            <div style={{ textAlign: 'center', padding: '40px 0' }}>
              <p style={{ color: 'var(--rp-secondary)' }}>
                文档准备已完成，请点击下方按钮开始 AI 评审。
              </p>
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                onClick={handleStartReview}
                loading={startMutation.isPending}
                style={{ marginTop: 12 }}
              >
                开始 AI 评审
              </Button>
            </div>
          )}
        </Card>
      )}

      {/* Phase 3: Human Review (placeholder) */}
      {wo.phase === 'human_review' && (
        <Card title="阶段三：人工审核" styles={{ body: { padding: 20 } }}>
          {/* Show phase 2 read-only summary */}
          <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
            <Descriptions.Item label="原始需求">
              <pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>
                {wo.original_requirement}
              </pre>
            </Descriptions.Item>
          </Descriptions>

          {/* Show current review results (read-only) */}
          {detailLoading ? (
            <LoadingState tip="加载评审详情…" />
          ) : reviewDetail ? (
            <RequirementResultsDisplay
              reviewDetail={reviewDetail}
              projectId={projectId}
              workOrderId={workOrderId}
              readOnly
            />
          ) : null}

          <Divider />
          <Alert
            message="人工审核页面将在 R5 接入"
            description="该功能依赖 Phase 10A-3 后端能力。当前工作单已提交人工审核，AI 评审和文档准备阶段已锁定。"
            type="info"
            showIcon
          />
        </Card>
      )}

      {/* Phase 4: Requirement Registry (placeholder) */}
      {wo.phase === 'requirement_registry' && (
        <Card title="阶段四：记入需求登记表" styles={{ body: { padding: 20 } }}>
          {/* Show read-only summary of all past phases */}
          <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
            <Descriptions.Item label="原始需求">
              <pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>
                {wo.original_requirement}
              </pre>
            </Descriptions.Item>
          </Descriptions>
          <Alert
            message="需求登记功能将在 R5 接入"
            description="记入需求登记表功能依赖 Phase 10A-3 后端能力，当前不可用。所有已完成的阶段结果均已保留。"
            type="info"
            showIcon
          />
        </Card>
      )}
    </div>
  );
}

// ── Requirement Results Sub-component ──

function RequirementResultsDisplay({
  reviewDetail,
  projectId,
  workOrderId,
  readOnly = false,
}: {
  reviewDetail: AIReviewDetail;
  projectId: string;
  workOrderId: string;
  readOnly?: boolean;
}) {
  const { message } = App.useApp();
  const updateMutation = useUpdateAIResults(projectId, workOrderId);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValues, setEditValues] = useState<Record<string, string>>({});

  const startEdit = (req: RequirementResult) => {
    setEditingId(req.requirement_id);
    setEditValues({
      title: req.title,
      description: req.description ?? '',
      requirement_type: req.requirement_type,
      user_role: req.user_role ?? '',
      scenario: req.scenario ?? '',
      expected_behavior: req.expected_behavior ?? '',
    });
  };

  const saveEdit = async (reqId: string) => {
    try {
      const allReqs = reviewDetail.requirements.map((r) => {
        if (r.requirement_id === reqId) {
          return { ...r, ...editValues };
        }
        return r;
      });
      await updateMutation.mutateAsync({
        reviewRunId: reviewDetail.review_run_id,
        requirements: allReqs,
      });
      message.success('已保存');
      setEditingId(null);
    } catch {
      message.error('保存失败');
    }
  };

  const columns = [
    { title: '类型', dataIndex: 'requirement_type', key: 'type', width: 100 },
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true },
    {
      title: '风险',
      dataIndex: 'risk_level',
      key: 'risk',
      width: 80,
      render: (v: string) => {
        const style = getStatusStyle(v);
        return (
          <Tag style={{ backgroundColor: style.bg, color: style.color, border: 'none' }}>
            {style.label}
          </Tag>
        );
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 90,
      render: (status: string) => <StatusTag status={status} />,
    },
  ];

  return (
    <div>
      {reviewDetail.requirements.length === 0 ? (
        <EmptyState title="暂无候选需求" description="AI 评审未产出候选需求。" />
      ) : (
        <>
          <Table
            dataSource={reviewDetail.requirements}
            columns={columns}
            rowKey="requirement_id"
            size="small"
            pagination={false}
            expandable={{
              expandedRowRender: (record: RequirementResult) => {
                if (editingId === record.requirement_id) {
                  return (
                    <div style={{ padding: 12 }}>
                      <Form layout="vertical" size="small">
                        <Form.Item label="标题">
                          <Input
                            value={editValues.title}
                            onChange={(e) => setEditValues((v) => ({ ...v, title: e.target.value }))}
                          />
                        </Form.Item>
                        <Form.Item label="描述">
                          <Input.TextArea
                            value={editValues.description}
                            onChange={(e) => setEditValues((v) => ({ ...v, description: e.target.value }))}
                            rows={2}
                          />
                        </Form.Item>
                        <Form.Item label="类型">
                          <Input
                            value={editValues.requirement_type}
                            onChange={(e) => setEditValues((v) => ({ ...v, requirement_type: e.target.value }))}
                          />
                        </Form.Item>
                        <Form.Item label="用户角色">
                          <Input
                            value={editValues.user_role}
                            onChange={(e) => setEditValues((v) => ({ ...v, user_role: e.target.value }))}
                          />
                        </Form.Item>
                        <Form.Item label="场景">
                          <Input.TextArea
                            value={editValues.scenario}
                            onChange={(e) => setEditValues((v) => ({ ...v, scenario: e.target.value }))}
                            rows={2}
                          />
                        </Form.Item>
                        <Form.Item label="期望行为">
                          <Input.TextArea
                            value={editValues.expected_behavior}
                            onChange={(e) => setEditValues((v) => ({ ...v, expected_behavior: e.target.value }))}
                            rows={2}
                          />
                        </Form.Item>
                        <Space>
                          <Button
                            type="primary"
                            size="small"
                            onClick={() => saveEdit(record.requirement_id)}
                            loading={updateMutation.isPending}
                          >
                            保存
                          </Button>
                          <Button size="small" onClick={() => setEditingId(null)}>
                            取消
                          </Button>
                        </Space>
                      </Form>
                    </div>
                  );
                }
                return (
                  <div style={{ padding: 12 }}>
                    <Descriptions size="small" column={2}>
                      <Descriptions.Item label="描述" span={2}>
                        {record.description || '—'}
                      </Descriptions.Item>
                      <Descriptions.Item label="用户角色">
                        {record.user_role || '—'}
                      </Descriptions.Item>
                      <Descriptions.Item label="场景">{record.scenario || '—'}</Descriptions.Item>
                      <Descriptions.Item label="期望行为" span={2}>
                        {record.expected_behavior || '—'}
                      </Descriptions.Item>
                      <Descriptions.Item label="业务规则" span={2}>
                        {record.business_rules.length > 0
                          ? record.business_rules.map((r, i) => (
                              <Tag key={i} style={{ marginBottom: 4 }}>{r}</Tag>
                            ))
                          : '—'}
                      </Descriptions.Item>
                      <Descriptions.Item label="验收标准" span={2}>
                        {record.acceptance_criteria.length > 0
                          ? record.acceptance_criteria.map((a, i) => (
                              <div key={i}>• {a}</div>
                            ))
                          : '—'}
                      </Descriptions.Item>
                      <Descriptions.Item label="置信度">
                        {record.confidence !== null ? `${(record.confidence * 100).toFixed(0)}%` : '—'}
                      </Descriptions.Item>
                    </Descriptions>
                    {record.evidence.length > 0 && (
                      <>
                        <Divider style={{ margin: '8px 0' }} />
                        <strong style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
                          Evidence ({record.evidence.length})
                        </strong>
                        {record.evidence.map((ev) => (
                          <div
                            key={ev.evidence_id}
                            style={{
                              marginTop: 6,
                              padding: '6px 10px',
                              backgroundColor: 'var(--rp-secondary-purple-bg)',
                              borderRadius: 6,
                              fontSize: 12,
                            }}
                          >
                            <div style={{ color: 'var(--rp-hint)' }}>{ev.reference}</div>
                            <div style={{ color: 'var(--rp-body)' }}>{ev.text_snippet}</div>
                          </div>
                        ))}
                      </>
                    )}
                    {!readOnly && (
                      <>
                        <Divider style={{ margin: '8px 0' }} />
                        <Button
                          size="small"
                          icon={<EditOutlined />}
                          onClick={() => startEdit(record)}
                        >
                          编辑
                        </Button>
                      </>
                    )}
                  </div>
                );
              },
            }}
          />
        </>
      )}
    </div>
  );
}
