import { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Button, Steps, Form, Input, Card, Tag, Space, Table, Alert,
  Divider, Descriptions, App, Spin, Radio, Select, Row, Col, Statistic,
} from 'antd';
import {
  SaveOutlined, ThunderboltOutlined, EditOutlined, SendOutlined,
  ArrowLeftOutlined, CheckCircleOutlined, ReloadOutlined,
} from '@ant-design/icons';
import { v4 as uuidv4 } from 'uuid';
import { useProjectContext } from '@/features/projects/context';
import { useRequirements } from '@/features/requirements/hooks';
import {
  useWorkOrder, useSaveDocumentPreparation, useStartAIReview,
  useAIReviews, useAIReviewDetail, useSubmitForHumanReview,
  useReviewDetail, useSaveReviewDecisions, useCompleteReview,
  useRetryRegistration, useRegistrationResult,
} from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { ErrorState } from '@/components/ErrorState';
import { EmptyState } from '@/components/EmptyState';
import { StatusTag } from '@/components/StatusTag';
import { getStatusStyle } from '@/lib/statusStyles';
import type {
  WorkOrder, AIReviewDetail, RequirementResult,
  AICandidateItem,
} from '../schemas';
import dayjs from 'dayjs';

const PHASE_LABELS: Record<string, string> = {
  document_preparation: '文档准备',
  ai_review: 'AI 需求评审',
  human_review: '人工审核',
  requirement_registration: '记入需求登记表',
};
const PHASE_ORDER = ['document_preparation', 'ai_review', 'human_review', 'requirement_registration'];

const DECISION_LABELS: Record<string, string> = {
  confirmed: '确认',
  confirmed_after_edit: '修改后确认',
  clarification_required: '待澄清',
  rejected: '驳回',
};
const REGISTRY_ACTION_LABELS: Record<string, string> = {
  create_new: '新增正式需求',
  update_existing: '更新已有需求',
  no_longer_applicable: '本版本不再适用',
};

export function WorkOrderDetailPage() {
  const { workOrderId } = useParams<{ workOrderId: string }>();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  const { data: wo, isLoading, isError, error, refetch } = useWorkOrder(projectId, workOrderId);

  // Poll when in running states
  useEffect(() => {
    if (!wo) return;
    const pollingPhases = new Set(['ai_review', 'human_review', 'requirement_registration']);
    const pollingStatuses = new Set(['queued', 'running', 'ai_review_queued', 'ai_review_running', 'registration_in_progress']);
    if (pollingPhases.has(wo.phase) && pollingStatuses.has(wo.status)) {
      const interval = setInterval(() => refetch(), 3000);
      return () => clearInterval(interval);
    }
  }, [wo, refetch]);

  // Document preparation form state
  const [editMode, setEditMode] = useState(false);
  const [formValues, setFormValues] = useState({ name: '', original_requirement: '', user_business_version: '', background: '', ai_review_goal: '' });
  const saveMutation = useSaveDocumentPreparation(projectId ?? '', workOrderId ?? '');
  const startMutation = useStartAIReview(projectId ?? '', workOrderId ?? '');
  const submitMutation = useSubmitForHumanReview(projectId ?? '', workOrderId ?? '');

  const { data: aiReviews } = useAIReviews(projectId, workOrderId);
  const currentReview = aiReviews?.find((r) => r.is_current);
  const { data: reviewDetail } = useAIReviewDetail(projectId, workOrderId, currentReview?.review_run_id);

  // Initialize form
  useEffect(() => {
    if (wo) {
      setFormValues({
        name: wo.name ?? '', original_requirement: wo.original_requirement ?? '',
        user_business_version: wo.user_business_version ?? '', background: wo.background ?? '',
        ai_review_goal: wo.ai_review_goal ?? '',
      });
    }
  }, [wo]);

  if (!projectId || !workOrderId) return <ErrorState message="缺少项目或工作单参数" />;
  if (isLoading) return <LoadingState tip="加载工作单详情…" fullPage />;
  if (isError) return <ErrorState message={error instanceof Error ? error.message : '无法加载工作单'} onRetry={() => refetch()} />;
  if (!wo) return <EmptyState title="工作单不存在" />;

  const currentStep = PHASE_ORDER.indexOf(wo.phase);

  const handleSave = async () => {
    if (!formValues.name.trim() || !formValues.original_requirement.trim()) { message.warning('名称和原始需求不能为空'); return; }
    try {
      await saveMutation.mutateAsync({
        name: formValues.name, original_requirement: formValues.original_requirement,
        user_business_version: formValues.user_business_version || undefined,
        background: formValues.background || undefined, ai_review_goal: formValues.ai_review_goal || undefined,
      });
      message.success('保存成功'); setEditMode(false);
    } catch { message.error('保存失败，请重试'); }
  };

  const handleStartReview = async () => {
    if (editMode) {
      try {
        await saveMutation.mutateAsync({
          name: formValues.name, original_requirement: formValues.original_requirement,
          user_business_version: formValues.user_business_version || undefined,
          background: formValues.background || undefined, ai_review_goal: formValues.ai_review_goal || undefined,
        });
        setEditMode(false);
      } catch { message.error('保存失败，无法开始评审'); return; }
    }
    try { await startMutation.mutateAsync(); message.success('AI 评审已启动'); refetch(); } catch { message.error('启动失败'); }
  };

  const handleSubmitHuman = async () => {
    try { await submitMutation.mutateAsync(); message.success('已提交人工审核'); refetch(); } catch { message.error('提交失败'); }
  };

  const showPhase1ReadOnly = wo.phase !== 'document_preparation';
  const showPhase2ReadOnly = PHASE_ORDER.indexOf(wo.phase) > PHASE_ORDER.indexOf('ai_review');
  const showPhase3Active = wo.phase === 'human_review';
  const showPhase4Active = wo.phase === 'requirement_registration';

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <div style={{ marginBottom: 20 }}>
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/work-orders')} style={{ padding: 0, marginBottom: 8 }}>返回工作单列表</Button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <h2 style={{ margin: 0, color: 'var(--rp-title)', fontWeight: 600, fontSize: 22 }}>{wo.name}</h2>
          <StatusTag status={wo.status} />
        </div>
      </div>

      <Steps current={currentStep} items={PHASE_ORDER.map((phase, i) => ({ title: PHASE_LABELS[phase], status: i < currentStep ? 'finish' : i === currentStep ? 'process' : 'wait' } as const))} style={{ marginBottom: 24 }} />

      {/* Phase 1 */}
      {(wo.phase === 'document_preparation' || showPhase1ReadOnly) && (
        <Card title="阶段一：文档准备" styles={{ body: { padding: 20 } }}>
          {wo.phase === 'document_preparation' && !editMode && (
            <>
              <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
                <Descriptions.Item label="名称">{wo.name}</Descriptions.Item>
                <Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{wo.original_requirement}</pre></Descriptions.Item>
                {wo.background && <Descriptions.Item label="背景">{wo.background}</Descriptions.Item>}
                {wo.ai_review_goal && <Descriptions.Item label="AI 评审目标">{wo.ai_review_goal}</Descriptions.Item>}
              </Descriptions>
              <Space>
                <Button icon={<EditOutlined />} onClick={() => setEditMode(true)}>编辑</Button>
                <Button type="primary" icon={<ThunderboltOutlined />} onClick={handleStartReview} loading={startMutation.isPending}>提交并开始 AI 评审</Button>
              </Space>
            </>
          )}
          {wo.phase === 'document_preparation' && editMode && (
            <Form layout="vertical">
              <Form.Item label="工作单名称" required><Input value={formValues.name} onChange={e => setFormValues(v => ({ ...v, name: e.target.value }))} maxLength={200} /></Form.Item>
              <Form.Item label="原始需求" required><Input.TextArea value={formValues.original_requirement} onChange={e => setFormValues(v => ({ ...v, original_requirement: e.target.value }))} rows={4} /></Form.Item>
              <Form.Item label="用户业务版本"><Input value={formValues.user_business_version} onChange={e => setFormValues(v => ({ ...v, user_business_version: e.target.value }))} maxLength={100} /></Form.Item>
              <Form.Item label="需求背景"><Input.TextArea value={formValues.background} onChange={e => setFormValues(v => ({ ...v, background: e.target.value }))} rows={3} /></Form.Item>
              <Form.Item label="AI 评审目标"><Input.TextArea value={formValues.ai_review_goal} onChange={e => setFormValues(v => ({ ...v, ai_review_goal: e.target.value }))} rows={2} /></Form.Item>
              <Space><Button type="primary" icon={<SaveOutlined />} onClick={handleSave} loading={saveMutation.isPending}>保存</Button><Button onClick={() => setEditMode(false)}>取消</Button></Space>
            </Form>
          )}
          {showPhase1ReadOnly && (
            <Descriptions column={1} size="small">
              <Descriptions.Item label="名称">{wo.name}</Descriptions.Item>
              <Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{wo.original_requirement}</pre></Descriptions.Item>
            </Descriptions>
          )}
        </Card>
      )}

      {/* Phase 2 */}
      {(wo.phase === 'ai_review' || showPhase2ReadOnly) && (
        <Card title="阶段二：AI 需求评审" styles={{ body: { padding: 20 } }}>
          <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
            <Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{wo.original_requirement}</pre></Descriptions.Item>
          </Descriptions>
          <Divider />
          {wo.phase === 'ai_review' && wo.status !== 'completed' && wo.status !== 'failed' ? (
            <div style={{ textAlign: 'center', padding: '40px 0' }}>
              <Spin size="large" tip={wo.status.includes('queued') ? '排队中…' : 'AI 正在分析需求…'}><div style={{ padding: 30 }} /></Spin>
            </div>
          ) : (
            reviewDetail && <ReadOnlyAIResults reviewDetail={reviewDetail} projectId={projectId} workOrderId={workOrderId ?? ''} />
          )}
          {wo.phase === 'ai_review' && (wo.status === 'completed' || wo.status === 'ai_review_pending_confirmation') && (
            <>
              <Divider /><Button type="primary" icon={<SendOutlined />} onClick={handleSubmitHuman} loading={submitMutation.isPending}>提交人工审核</Button>
            </>
          )}
          {showPhase2ReadOnly && reviewDetail && <ReadOnlyAIResults reviewDetail={reviewDetail} projectId={projectId} workOrderId={workOrderId ?? ''} readOnly />}
        </Card>
      )}

      {/* Phase 3: Human Review */}
      {showPhase3Active && <HumanReviewPhase projectId={projectId} workOrderId={workOrderId ?? ''} wo={wo} onRefresh={() => refetch()} />}

      {/* Phase 4: Registration */}
      {showPhase4Active && <RegistrationPhase projectId={projectId} workOrderId={workOrderId ?? ''} wo={wo} />}
    </div>
  );
}

// ── Read-only AI Results ──
function ReadOnlyAIResults({ reviewDetail }: { reviewDetail: AIReviewDetail; projectId: string; workOrderId: string; readOnly?: boolean }) {
  if (reviewDetail.requirements.length === 0) return <EmptyState title="暂无候选需求" />;

  const columns = [
    { title: '类型', dataIndex: 'requirement_type', key: 'type', width: 100 },
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true },
    { title: '风险', dataIndex: 'risk_level', key: 'risk', width: 80, render: (v: string) => <Tag style={{ backgroundColor: getStatusStyle(v).bg, color: getStatusStyle(v).color, border: 'none' }}>{getStatusStyle(v).label}</Tag> },
  ];

  return (
    <Table dataSource={reviewDetail.requirements} columns={columns} rowKey="requirement_id" size="small" pagination={false}
      expandable={{ expandedRowRender: (r: RequirementResult) => (
        <div style={{ padding: 12 }}>
          <Descriptions size="small" column={2}>
            <Descriptions.Item label="描述" span={2}>{r.description || '—'}</Descriptions.Item>
            <Descriptions.Item label="用户角色">{r.user_role || '—'}</Descriptions.Item>
            <Descriptions.Item label="场景">{r.scenario || '—'}</Descriptions.Item>
            <Descriptions.Item label="业务规则" span={2}>{r.business_rules.length > 0 ? r.business_rules.map((br, i) => <Tag key={i}>{br}</Tag>) : '—'}</Descriptions.Item>
            <Descriptions.Item label="验收标准" span={2}>{r.acceptance_criteria.length > 0 ? r.acceptance_criteria.map((a, i) => <div key={i}>• {a}</div>) : '—'}</Descriptions.Item>
          </Descriptions>
          {r.evidence.length > 0 && (
            <>
              <Divider style={{ margin: '8px 0' }} />
              <strong style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>Evidence ({r.evidence.length})</strong>
              {r.evidence.map(ev => (
                <div key={ev.evidence_id} style={{ marginTop: 6, padding: '6px 10px', backgroundColor: 'var(--rp-secondary-purple-bg)', borderRadius: 6, fontSize: 12 }}>
                  <div style={{ color: 'var(--rp-hint)' }}>{ev.reference}</div>
                  <div>{ev.text_snippet}</div>
                </div>
              ))}
            </>
          )}
        </div>
      )}}
    />
  );
}

// ── Phase 3: Human Review ──
function HumanReviewPhase({ projectId, workOrderId, onRefresh }: { projectId: string; workOrderId: string; wo: WorkOrder; onRefresh: () => void }) {
  const { message } = App.useApp();
  const { data: reviewDetail, isLoading: rdLoading } = useReviewDetail(projectId, workOrderId);
  const saveDecisionsMutation = useSaveReviewDecisions(projectId, workOrderId);
  const completeMutation = useCompleteReview(projectId, workOrderId);
  const { data: existingReqs } = useRequirements(projectId);

  // Decision state per candidate
  const [decisions, setDecisions] = useState<Record<string, {
    decision: string; registry_action: string | null; target_requirement_id: string | null;
    edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string;
  }>>({});
  const submissionIdRef = useRef(uuidv4());
  const [saveTime, setSaveTime] = useState<string | null>(null);

  // Load saved decisions from API
  useEffect(() => {
    if (!reviewDetail) return;
    const map: typeof decisions = {};
    for (const sd of reviewDetail.saved_decisions) {
      map[sd.requirement_id] = {
        decision: sd.decision,
        registry_action: sd.registry_action ?? null,
        target_requirement_id: sd.target_requirement_id ?? null,
        edited_content: sd.edited_content ?? null,
        clarification_note: sd.clarification_note ?? '',
        rejection_reason: sd.rejection_reason ?? '',
      };
    }
    setDecisions(map);
  }, [reviewDetail]);

  const getDecision = useCallback((reqId: string) => decisions[reqId], [decisions]);
  const setDecision = useCallback((reqId: string, patch: Partial<typeof decisions[string]>) => {
    setDecisions(prev => ({ ...prev, [reqId]: { ...(prev[reqId] || { decision: 'confirmed', registry_action: 'create_new', target_requirement_id: null, edited_content: null, clarification_note: '', rejection_reason: '' }), ...patch } }));
  }, []);

  const handleSave = async () => {
    const entries = Object.entries(decisions).map(([reqId, d]) => ({
      requirement_id: reqId,
      decision: d.decision as 'confirmed' | 'confirmed_after_edit' | 'clarification_required' | 'rejected',
      registry_action: d.decision === 'rejected' ? null : (d.registry_action as 'create_new' | 'update_existing' | 'no_longer_applicable' | null | undefined),
      target_requirement_id: (d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') ? d.target_requirement_id : undefined,
      edited_content: d.decision === 'confirmed_after_edit' ? (d.edited_content as Record<string, unknown> | null) : undefined,
      clarification_note: d.decision === 'clarification_required' ? (d.clarification_note || undefined) : undefined,
      rejection_reason: d.decision === 'rejected' ? (d.rejection_reason || undefined) : undefined,
      comment: undefined,
    }));
    if (entries.length === 0) { message.warning('没有需要保存的决定'); return; }
    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const result = await saveDecisionsMutation.mutateAsync({ submission_id: submissionIdRef.current, decisions: entries as any });
      setSaveTime(dayjs().format('HH:mm:ss'));
      if (result.idempotent) message.success('决定已保存（幂等）'); else message.success(`已保存 ${result.accepted_count} 条决定`);
    } catch (e: unknown) {
      if (e instanceof Error && e.message.includes('409')) { message.error('提交冲突：submission_id 已使用但 payload 不同，请重新保存'); submissionIdRef.current = uuidv4(); }
      else message.error('保存失败，请重试');
    }
  };

  const handleComplete = async () => {
    const totalCandidates = reviewDetail?.ai_candidates.length ?? 0;
    const decidedCount = Object.keys(decisions).length;
    if (decidedCount < totalCandidates) {
      message.error(`还有 ${totalCandidates - decidedCount} 条候选未处理，请完成全部决定后再提交`);
      const firstUndecided = reviewDetail?.ai_candidates.find(c => !decisions[c.requirement_id]);
      if (firstUndecided) { document.getElementById(`candidate-${firstUndecided.requirement_id}`)?.scrollIntoView({ behavior: 'smooth' }); }
      return;
    }
    // Save unsaved first if any
    try { await handleSave(); } catch { message.error('先保存决定失败'); return; }
    try {
      const result = await completeMutation.mutateAsync();
      message.success(`审核完成！已登记 ${result.create_new_count + result.update_existing_count + result.no_longer_applicable_count} 条需求`);
      if (result.failed_entries.length > 0) message.warning(`${result.failed_entries.length} 条登记失败`);
      onRefresh();
    } catch { message.error('完成审核失败'); }
  };

  if (rdLoading) return <LoadingState tip="加载审核详情…" />;
  if (!reviewDetail) return <EmptyState title="无法加载审核详情" />;

  const candidates = reviewDetail.ai_candidates;
  const decidedIds = new Set(Object.keys(decisions));

  return (
    <Card title="阶段三：人工审核" styles={{ body: { padding: 20 } }}>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ color: 'var(--rp-secondary)' }}>
          已处理 {decidedIds.size} / {candidates.length}  未处理 {candidates.length - decidedIds.size}
        </span>
        {saveTime && <span style={{ color: 'var(--rp-hint)', fontSize: 12 }}>上次保存：{saveTime}</span>}
      </div>

      {candidates.map((candidate) => (
        <CandidateReviewCard
          key={candidate.requirement_id}
          candidate={candidate}
          decision={getDecision(candidate.requirement_id)}
          onDecisionChange={(patch) => setDecision(candidate.requirement_id, patch)}
          existingReqs={existingReqs ?? []}
          projectId={projectId}
          workOrderId={workOrderId}
        />
      ))}

      {/* Sticky action bar */}
      <div style={{ position: 'sticky', bottom: 0, backgroundColor: '#FFFFFF', borderTop: '1px solid var(--rp-normal-border)', padding: '12px 0', display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 16, zIndex: 5 }}>
        <span>已处理 {decidedIds.size} / {candidates.length} {decidedIds.size < candidates.length && <span style={{ color: 'var(--rp-pending)' }}>还有 {candidates.length - decidedIds.size} 条未处理</span>}</span>
        <Space>
          <Button icon={<SaveOutlined />} onClick={handleSave} loading={saveDecisionsMutation.isPending}>保存当前审核</Button>
          <Button type="primary" icon={<CheckCircleOutlined />} onClick={handleComplete} loading={completeMutation.isPending}>完成审核并提交</Button>
        </Space>
      </div>
    </Card>
  );
}

// ── Single Candidate Review Card ──
function CandidateReviewCard({
  candidate, decision, onDecisionChange, existingReqs, projectId, workOrderId,
}: {
  candidate: AICandidateItem; decision?: { decision: string; registry_action: string | null; target_requirement_id: string | null; edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string };
  onDecisionChange: (patch: Partial<{ decision: string; registry_action: string | null; target_requirement_id: string | null; edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string }>) => void;
  existingReqs: { id: string; title: string | null; status: string; current_version: number }[];
  projectId: string; workOrderId: string;
}) {
  const { data: aiDetail } = useAIReviewDetail(projectId, workOrderId, undefined as unknown as string);
  const d = decision;

  // Get full AI candidate data
  const fullCandidate = aiDetail?.requirements.find(r => r.requirement_id === candidate.requirement_id);

  const reqOptions = existingReqs.map(r => ({
    value: r.id,
    label: `${r.title || r.id.slice(0, 8)} (v${r.current_version})`,
  }));

  return (
    <div id={`candidate-${candidate.requirement_id}`} style={{ border: '1px solid var(--rp-normal-border)', borderRadius: 8, padding: 16, marginBottom: 12, backgroundColor: d ? 'var(--rp-secondary-purple-bg)' : '#FFFFFF' }}>
      {/* Candidate summary */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 8 }}>
        <div>
          <Tag>{candidate.requirement_type}</Tag>
          <strong style={{ marginLeft: 8 }}>{candidate.title}</strong>
          {fullCandidate && <StatusTag status={fullCandidate.status} />}
          {d && <Tag color="purple" style={{ marginLeft: 8 }}>已决定：{DECISION_LABELS[d.decision]}</Tag>}
        </div>
      </div>

      {/* Abbreviated description */}
      {candidate.description && <p style={{ color: 'var(--rp-secondary)', fontSize: 13, marginBottom: 12 }}>{candidate.description.slice(0, 200)}</p>}

      {/* Decision controls */}
      <div style={{ marginBottom: 12 }}>
        <div style={{ marginBottom: 8, fontWeight: 500, fontSize: 13, color: 'var(--rp-title)' }}>审查决定</div>
        <Radio.Group
          value={d?.decision ?? 'confirmed'}
          onChange={e => onDecisionChange({ decision: e.target.value, registry_action: e.target.value === 'rejected' ? null : (d?.registry_action ?? 'create_new'), edited_content: e.target.value === 'confirmed_after_edit' ? (d?.edited_content ?? { title: candidate.title, requirement_type: candidate.requirement_type }) : null })}
          optionType="button" buttonStyle="solid" size="small"
        >
          <Radio.Button value="confirmed">确认</Radio.Button>
          <Radio.Button value="confirmed_after_edit">修改后确认</Radio.Button>
          <Radio.Button value="clarification_required">待澄清</Radio.Button>
          <Radio.Button value="rejected">驳回</Radio.Button>
        </Radio.Group>
      </div>

      {/* Decision-specific fields */}
      {d?.decision === 'confirmed_after_edit' && (
        <div style={{ marginBottom: 12, padding: 12, backgroundColor: '#FAFAFC', borderRadius: 6 }}>
          <div style={{ fontWeight: 500, fontSize: 13, marginBottom: 8 }}>编辑内容</div>
          <Form layout="vertical" size="small">
            <Form.Item label="标题"><Input value={(d.edited_content as Record<string, string>)?.title || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), title: e.target.value } })} /></Form.Item>
            <Form.Item label="描述"><Input.TextArea value={(d.edited_content as Record<string, string>)?.description || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), description: e.target.value } })} rows={2} /></Form.Item>
            <Form.Item label="需求类型">
              <Select value={(d.edited_content as Record<string, string>)?.requirement_type || 'functional'} onChange={v => onDecisionChange({ edited_content: { ...(d.edited_content || {}), requirement_type: v } })}
                options={['functional','business_rule','permission','non_functional','data','integration'].map(t => ({ value: t, label: t }))} />
            </Form.Item>
            <Form.Item label="用户角色"><Input value={(d.edited_content as Record<string, string>)?.user_role || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), user_role: e.target.value } })} /></Form.Item>
            <Form.Item label="场景"><Input.TextArea value={(d.edited_content as Record<string, string>)?.scenario || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), scenario: e.target.value } })} rows={2} /></Form.Item>
            <Form.Item label="期望行为"><Input.TextArea value={(d.edited_content as Record<string, string>)?.expected_behavior || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), expected_behavior: e.target.value } })} rows={2} /></Form.Item>
          </Form>
        </div>
      )}

      {d?.decision === 'clarification_required' && (
        <div style={{ marginBottom: 12 }}>
          <Form.Item label="澄清说明" required help="该需求将记入需求登记表，并标记为待澄清。">
            <Input.TextArea value={d.clarification_note} onChange={e => onDecisionChange({ clarification_note: e.target.value })} rows={2} placeholder="说明需要澄清的内容…" maxLength={2000} />
          </Form.Item>
        </div>
      )}

      {d?.decision === 'rejected' && (
        <div style={{ marginBottom: 12 }}>
          <Form.Item label="驳回原因" required help="该候选只保留审核记录，不会写入需求登记表。">
            <Input.TextArea value={d.rejection_reason} onChange={e => onDecisionChange({ rejection_reason: e.target.value })} rows={2} placeholder="说明驳回原因…" maxLength={2000} />
          </Form.Item>
        </div>
      )}

      {/* Registry action (not for rejected) */}
      {d?.decision !== 'rejected' && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontWeight: 500, fontSize: 13, marginBottom: 8 }}>登记动作</div>
          <Radio.Group value={d?.registry_action ?? 'create_new'} onChange={e => onDecisionChange({ registry_action: e.target.value, target_requirement_id: null })} optionType="button" buttonStyle="solid" size="small">
            <Radio.Button value="create_new">{REGISTRY_ACTION_LABELS.create_new}</Radio.Button>
            <Radio.Button value="update_existing">{REGISTRY_ACTION_LABELS.update_existing}</Radio.Button>
            <Radio.Button value="no_longer_applicable">{REGISTRY_ACTION_LABELS.no_longer_applicable}</Radio.Button>
          </Radio.Group>

          {(d?.registry_action === 'update_existing' || d?.registry_action === 'no_longer_applicable') && (
            <div style={{ marginTop: 8 }}>
              <Form.Item label="目标需求" required help={d.registry_action === 'update_existing' ? '选择要更新的已有需求' : '选择标记为不再适用的已有需求'}>
                <Select
                  showSearch value={d.target_requirement_id ?? undefined}
                  onChange={v => onDecisionChange({ target_requirement_id: v })}
                  options={reqOptions} placeholder="搜索并选择需求…"
                  filterOption={(input, option) => (option?.label as string)?.toLowerCase().includes(input.toLowerCase())}
                  style={{ width: '100%' }}
                />
              </Form.Item>
            </div>
          )}

          {d?.registry_action === 'no_longer_applicable' && (
            <Alert message="不会删除历史需求，将创建新的版本记录表示本版本不再适用。" type="info" showIcon style={{ marginTop: 8 }} />
          )}
        </div>
      )}
    </div>
  );
}

// ── Phase 4: Registration ──
function RegistrationPhase({ projectId, workOrderId, wo }: { projectId: string; workOrderId: string; wo: WorkOrder }) {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { data: summary, isLoading } = useRegistrationResult(projectId, workOrderId);
  const retryMutation = useRetryRegistration(projectId, workOrderId);
  const { data: reviewDetail } = useReviewDetail(projectId, workOrderId);

  const handleRetry = async () => {
    try { await retryMutation.mutateAsync(); message.success('重新登记成功'); } catch { message.error('重试失败'); }
  };

  if (isLoading) return <LoadingState tip="加载登记结果…" />;

  const isFailed = wo.status === 'registration_failed';
  const isCompleted = wo.status === 'completed';

  return (
    <Card title="阶段四：记入需求登记表" styles={{ body: { padding: 20 } }}>
      {isFailed && (
        <Alert
          type="error" message="部分需求登记失败"
          description="人工审核结果已保留，以下需求未能成功登记。您可以重试登记。"
          showIcon style={{ marginBottom: 16 }}
        />
      )}

      {isCompleted && (
        <Alert type="success" message="已记入需求登记表" description="所有需求已成功登记。" showIcon style={{ marginBottom: 16 }} />
      )}

      {/* Summary stats */}
      {summary && (
        <>
          <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
            <Col xs={12} sm={6}><Card size="small"><Statistic title="确认" value={summary.counts.confirmed || 0} /></Card></Col>
            <Col xs={12} sm={6}><Card size="small"><Statistic title="修改后确认" value={summary.counts.confirmed_after_edit || 0} /></Card></Col>
            <Col xs={12} sm={6}><Card size="small"><Statistic title="待澄清" value={summary.counts.clarification_required || 0} /></Card></Col>
            <Col xs={12} sm={6}><Card size="small"><Statistic title="驳回" value={summary.counts.rejected || 0} /></Card></Col>
            <Col xs={8} sm={4}><Card size="small"><Statistic title="新增" value={summary.counts.create_new || 0} /></Card></Col>
            <Col xs={8} sm={4}><Card size="small"><Statistic title="更新" value={summary.counts.update_existing || 0} /></Card></Col>
            <Col xs={8} sm={4}><Card size="small"><Statistic title="不再适用" value={summary.counts.no_longer_applicable || 0} /></Card></Col>
          </Row>

          {/* Saved decisions table */}
          {reviewDetail?.saved_decisions && reviewDetail.saved_decisions.length > 0 && (
            <Table
              dataSource={reviewDetail.saved_decisions}
              columns={[
                { title: '候选', dataIndex: 'requirement_id', key: 'id', ellipsis: true, render: (v: string) => v.slice(0, 8) + '…' },
                { title: '决定', dataIndex: 'decision', key: 'decision', width: 120, render: (v: string) => DECISION_LABELS[v] ?? v },
                { title: '登记动作', dataIndex: 'registry_action', key: 'action', width: 140, render: (v: string | null) => v ? REGISTRY_ACTION_LABELS[v] ?? v : '—' },
                { title: '目标需求', dataIndex: 'target_requirement_id', key: 'target', width: 180, ellipsis: true, render: (v: string | null) => v ? v.slice(0, 8) + '…' : '—' },
              ]}
              rowKey="requirement_id" size="small" pagination={false} style={{ marginBottom: 16 }}
            />
          )}
        </>
      )}

      {/* Actions */}
      <Divider />
      <Space>
        {isFailed && (
          <Button type="primary" icon={<ReloadOutlined />} onClick={handleRetry} loading={retryMutation.isPending}>重新记入需求登记表</Button>
        )}
        <Button onClick={() => navigate('/requirements')}>查看需求登记表</Button>
        <Button onClick={() => navigate('/work-orders')}>返回工作单列表</Button>
      </Space>
    </Card>
  );
}
