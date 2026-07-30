import { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Button, Steps, Form, Input, Card, Tag, Space, Table, Alert,
  Divider, Descriptions, App, Spin, Radio, Select, Row, Col, Statistic,
  Collapse, Typography,
} from 'antd';
import {
  SaveOutlined, ThunderboltOutlined, EditOutlined, SendOutlined,
  ArrowLeftOutlined, CheckCircleOutlined, ReloadOutlined,
  CaretRightOutlined,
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
import { label } from '@/lib/labels';
import type { WorkOrder, AIReviewDetail, AICandidateItem } from '../schemas';
import dayjs from 'dayjs';

const { Text } = Typography;
const PHASE_ORDER = ['document_preparation', 'ai_review', 'human_review', 'requirement_registration'];

function isDecisionComplete(d: { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null } | undefined): boolean {
  if (!d || !d.decision) return false;
  switch (d.decision) {
    case 'confirmed':
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    case 'confirmed_after_edit':
      if (!d.edited_content || !(d.edited_content as Record<string, string>).title?.trim()) return false;
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    case 'clarification_required':
      return !!(d.clarification_note?.trim());
    case 'rejected':
      return !!(d.rejection_reason?.trim());
    default:
      return false;
  }
}

export function WorkOrderDetailPage() {
  const { workOrderId } = useParams<{ workOrderId: string }>();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;
  const { data: wo, isLoading, isError, error, refetch } = useWorkOrder(projectId, workOrderId);

  useEffect(() => {
    if (!wo) return;
    const polling = new Set(['queued', 'running', 'ai_review_queued', 'ai_review_running', 'registration_in_progress']);
    if (polling.has(wo.status)) {
      const interval = setInterval(() => refetch(), 3000);
      return () => clearInterval(interval);
    }
  }, [wo, refetch]);

  const [editMode, setEditMode] = useState(false);
  const [formValues, setFormValues] = useState({ name: '', original_requirement: '', user_business_version: '', background: '', ai_review_goal: '' });
  const saveMutation = useSaveDocumentPreparation(projectId ?? '', workOrderId ?? '');
  const startMutation = useStartAIReview(projectId ?? '', workOrderId ?? '');
  const submitMutation = useSubmitForHumanReview(projectId ?? '', workOrderId ?? '');
  const { data: aiReviews } = useAIReviews(projectId, workOrderId);
  const currentReview = aiReviews?.find((r) => r.is_current);
  const { data: aiReviewDetail } = useAIReviewDetail(projectId, workOrderId, currentReview?.review_run_id);

  useEffect(() => {
    if (wo) setFormValues({ name: wo.name ?? '', original_requirement: wo.original_requirement ?? '', user_business_version: wo.user_business_version ?? '', background: wo.background ?? '', ai_review_goal: wo.ai_review_goal ?? '' });
  }, [wo]);

  if (!projectId || !workOrderId) return <ErrorState message="缺少项目或工作单参数" />;
  if (isLoading) return <LoadingState tip="加载工作单详情…" fullPage />;
  if (isError) return <ErrorState message={error instanceof Error ? error.message : '无法加载工作单'} onRetry={() => refetch()} />;
  if (!wo) return <EmptyState title="工作单不存在" />;

  const currentStep = PHASE_ORDER.indexOf(wo.phase);

  const handleSave = async () => {
    if (!formValues.name.trim() || !formValues.original_requirement.trim()) { message.warning('名称和原始需求不能为空'); return; }
    try {
      await saveMutation.mutateAsync({ name: formValues.name, original_requirement: formValues.original_requirement, user_business_version: formValues.user_business_version || undefined, background: formValues.background || undefined, ai_review_goal: formValues.ai_review_goal || undefined });
      message.success('保存成功'); setEditMode(false);
    } catch { message.error('保存失败'); }
  };

  const handleStartReview = async () => {
    if (editMode) { try { await saveMutation.mutateAsync({ name: formValues.name, original_requirement: formValues.original_requirement, user_business_version: formValues.user_business_version || undefined, background: formValues.background || undefined, ai_review_goal: formValues.ai_review_goal || undefined }); setEditMode(false); } catch { message.error('保存失败'); return; } }
    try { await startMutation.mutateAsync(); message.success('AI 评审已启动'); refetch(); } catch { message.error('启动失败'); }
  };

  const handleSubmitHuman = async () => {
    try { await submitMutation.mutateAsync(); message.success('已提交人工审核'); refetch(); } catch { message.error('提交失败'); }
  };

  const inPhase = (p: string) => wo.phase === p;
  const pastPhase = (p: string) => PHASE_ORDER.indexOf(wo.phase) > PHASE_ORDER.indexOf(p);

  return (
    <div style={{ maxWidth: 1440, margin: '0 auto', width: '100%' }}>
      <div style={{ marginBottom: 20 }}>
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/work-orders')} style={{ padding: 0, marginBottom: 8, color: 'var(--rp-secondary)' }}>返回工作单列表</Button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <h2 style={{ margin: 0, color: 'var(--rp-title)', fontWeight: 600, fontSize: 20 }}>{wo.name}</h2>
          <StatusTag status={wo.status} />
        </div>
      </div>
      <Steps current={currentStep} size="small" items={PHASE_ORDER.map((p, i) => ({ title: label.workOrderPhase(p), status: (i < currentStep ? 'finish' : i === currentStep ? 'process' : 'wait') as 'finish' | 'process' | 'wait' }))} style={{ marginBottom: 24 }} />

      <Alert message="模拟 AI 结果，仅用于本地流程验证" type="info" showIcon style={{ marginBottom: 16 }} banner />

      {/* Phase 1 */}
      <Collapse ghost size="small" defaultActiveKey={inPhase('document_preparation') ? ['phase1'] : []}
        items={[{ key: 'phase1',
          label: <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}><span style={{ fontWeight: 600 }}>{label.workOrderPhase('document_preparation')}</span>{pastPhase('document_preparation') && <Tag color="success">已完成</Tag>}{inPhase('document_preparation') && <Text type="secondary">{wo.name}</Text>}</div>,
          children: (
            <Card styles={{ body: { padding: 20 } }}>
              {inPhase('document_preparation') && !editMode && (<><Descriptions column={1} size="small" style={{ marginBottom: 16 }}><Descriptions.Item label="名称">{wo.name}</Descriptions.Item>{wo.user_business_version && <Descriptions.Item label="业务版本">{wo.user_business_version}</Descriptions.Item>}<Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>{wo.original_requirement}</pre></Descriptions.Item>{wo.background && <Descriptions.Item label="背景">{wo.background}</Descriptions.Item>}{wo.ai_review_goal && <Descriptions.Item label="AI 评审目标">{wo.ai_review_goal}</Descriptions.Item>}</Descriptions><Space><Button icon={<EditOutlined />} onClick={() => setEditMode(true)}>编辑</Button><Button type="primary" icon={<ThunderboltOutlined />} onClick={handleStartReview} loading={startMutation.isPending}>提交并开始 AI 评审</Button></Space></>)}
              {(inPhase('document_preparation') && editMode) && (<Form layout="vertical" size="small"><Form.Item label="名称" required><Input value={formValues.name} onChange={e => setFormValues(v => ({ ...v, name: e.target.value }))} maxLength={200} /></Form.Item><Form.Item label="原始需求" required><Input.TextArea value={formValues.original_requirement} onChange={e => setFormValues(v => ({ ...v, original_requirement: e.target.value }))} rows={4} /></Form.Item><Form.Item label="业务版本"><Input value={formValues.user_business_version} onChange={e => setFormValues(v => ({ ...v, user_business_version: e.target.value }))} maxLength={100} /></Form.Item><Form.Item label="需求背景"><Input.TextArea value={formValues.background} onChange={e => setFormValues(v => ({ ...v, background: e.target.value }))} rows={3} /></Form.Item><Form.Item label="AI 评审目标"><Input.TextArea value={formValues.ai_review_goal} onChange={e => setFormValues(v => ({ ...v, ai_review_goal: e.target.value }))} rows={2} /></Form.Item><Space><Button type="primary" icon={<SaveOutlined />} onClick={handleSave} loading={saveMutation.isPending}>保存</Button><Button onClick={() => setEditMode(false)}>取消</Button></Space></Form>)}
              {pastPhase('document_preparation') && (<Descriptions column={1} size="small"><Descriptions.Item label="名称">{wo.name}</Descriptions.Item>{wo.user_business_version && <Descriptions.Item label="业务版本">{wo.user_business_version}</Descriptions.Item>}<Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>{wo.original_requirement}</pre></Descriptions.Item></Descriptions>)}
            </Card>
          ),
        }]} />

      {/* Phase 2 */}
      <Collapse ghost size="small" defaultActiveKey={inPhase('ai_review') ? ['phase2'] : []}
        items={[{ key: 'phase2',
          label: <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}><span style={{ fontWeight: 600 }}>{label.workOrderPhase('ai_review')}</span>{pastPhase('ai_review') && <Tag color="success">已完成</Tag>}{currentReview && <Tag>{aiReviewDetail?.requirements.length ?? 0} 条候选</Tag>}</div>,
          children: (
            <Card styles={{ body: { padding: 20 } }}>
              <Descriptions column={1} size="small" style={{ marginBottom: 16 }}><Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>{wo.original_requirement}</pre></Descriptions.Item></Descriptions>
              <Divider />
              {inPhase('ai_review') && wo.status !== 'completed' && wo.status !== 'ai_review_pending_confirmation' && (<div style={{ textAlign: 'center', padding: '40px 0' }}><Spin size="large" tip={wo.status.includes('queued') ? '排队中…' : 'AI 正在分析需求…'}><div style={{ padding: 30 }} /></Spin></div>)}
              {(aiReviewDetail && aiReviewDetail.requirements.length > 0) && <ReadOnlyAIResults reviewDetail={aiReviewDetail} />}
              {inPhase('ai_review') && (wo.status === 'completed' || wo.status === 'ai_review_pending_confirmation') && (<><Divider /><Button type="primary" icon={<SendOutlined />} onClick={handleSubmitHuman} loading={submitMutation.isPending}>提交人工审核</Button></>)}
            </Card>
          ),
        }]} />

      {/* Phase 3 */}
      {wo.phase === 'human_review' && (
        <Card title={<span style={{ fontWeight: 600 }}>{label.workOrderPhase('human_review')}</span>} styles={{ body: { padding: 20 } }}>
          <HumanReviewPhase projectId={projectId} workOrderId={workOrderId ?? ''} aiDetail={aiReviewDetail} onRefresh={() => refetch()} />
        </Card>
      )}

      {/* Phase 4 */}
      {wo.phase === 'requirement_registration' && (
        <Card title={<span style={{ fontWeight: 600 }}>{label.workOrderPhase('requirement_registration')}</span>} styles={{ body: { padding: 20 } }}>
          <RegistrationPhase projectId={projectId} workOrderId={workOrderId ?? ''} wo={wo} />
        </Card>
      )}
    </div>
  );
}

function ReadOnlyAIResults({ reviewDetail }: { reviewDetail: AIReviewDetail }) {
  if (reviewDetail.requirements.length === 0) return <EmptyState title="暂无候选需求" />;
  return (
    <Table dataSource={reviewDetail.requirements} rowKey="requirement_id" size="small" pagination={false}
      columns={[
        { title: '类型', dataIndex: 'requirement_type', key: 'type', width: 100, render: (v: string) => <Tag>{label.requirementType(v)}</Tag> },
        { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true },
        { title: '风险', dataIndex: 'risk_level', key: 'risk', width: 80, render: (v: string) => <Tag color={v === 'high' || v === 'critical' ? 'error' : v === 'medium' ? 'warning' : 'default'}>{label.risk(v)}</Tag> },
        { title: 'Evidence', dataIndex: 'evidence', key: 'ev', width: 80, render: (ev: unknown[]) => (ev ?? []).length },
      ]}
      expandable={{ expandedRowRender: (r) => (
        <div style={{ padding: 12 }}>
          <Descriptions size="small" column={2}>
            <Descriptions.Item label="描述" span={2}>{r.description || '—'}</Descriptions.Item>
            <Descriptions.Item label="用户角色">{r.user_role || '—'}</Descriptions.Item>
            <Descriptions.Item label="场景">{r.scenario || '—'}</Descriptions.Item>
            <Descriptions.Item label="业务规则" span={2}>{r.business_rules.length > 0 ? r.business_rules.map((br, i) => <Tag key={i}>{br}</Tag>) : '—'}</Descriptions.Item>
            <Descriptions.Item label="验收标准" span={2}>{r.acceptance_criteria.length > 0 ? r.acceptance_criteria.map((a, i) => <div key={i}>• {a}</div>) : '—'}</Descriptions.Item>
          </Descriptions>
          {r.evidence.length > 0 && (<><Divider style={{ margin: '8px 0' }} /><strong style={{ fontSize: 12 }}>Evidence ({r.evidence.length})</strong>{r.evidence.map(ev => (<div key={ev.evidence_id} style={{ marginTop: 6, padding: '6px 10px', backgroundColor: 'var(--rp-secondary-purple-bg)', borderRadius: 6, fontSize: 12 }}><div style={{ color: 'var(--rp-hint)' }}>{ev.reference}</div><div>{ev.text_snippet}</div></div>))}</>)}
        </div>
      )}}
    />
  );
}

function HumanReviewPhase({ projectId, workOrderId, aiDetail, onRefresh }: { projectId: string; workOrderId: string; aiDetail: AIReviewDetail | undefined; onRefresh: () => void }) {
  const { message } = App.useApp();
  const { data: reviewDetail, isLoading: rdLoading } = useReviewDetail(projectId, workOrderId);
  const saveDecisionsMutation = useSaveReviewDecisions(projectId, workOrderId);
  const completeMutation = useCompleteReview(projectId, workOrderId);
  const [decisions, setDecisions] = useState<Record<string, { decision: string; registry_action: string | null; target_requirement_id: string | null; edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string }>>({});
  const submissionIdRef = useRef(uuidv4());
  const [saveTime, setSaveTime] = useState<string | null>(null);

  useEffect(() => {
    if (!reviewDetail) return;
    const map: typeof decisions = {};
    for (const sd of reviewDetail.saved_decisions) {
      map[sd.requirement_id] = { decision: sd.decision, registry_action: sd.registry_action ?? null, target_requirement_id: sd.target_requirement_id ?? null, edited_content: sd.edited_content ?? null, clarification_note: sd.clarification_note ?? '', rejection_reason: sd.rejection_reason ?? '' };
    }
    setDecisions(map);
  }, [reviewDetail]);

  const getDecision = useCallback((reqId: string) => decisions[reqId], [decisions]);
  const setDecision = useCallback((reqId: string, patch: Partial<{ decision: string; registry_action: string | null; target_requirement_id: string | null; edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string }>) => {
    setDecisions(prev => {
      const existing = prev[reqId];
      if (!existing) return { ...prev, [reqId]: { decision: '', registry_action: null, target_requirement_id: null, edited_content: null, clarification_note: '', rejection_reason: '', ...patch } };
      return { ...prev, [reqId]: { ...existing, ...patch } };
    });
  }, []);

  const candidates = aiDetail?.requirements ?? [];
  const decidedCount = Object.values(decisions).filter(d => isDecisionComplete(d)).length;
  const totalCount = candidates.length;
  const pendingCount = totalCount - decidedCount;

  const handleSave = async () => {
    const entries = Object.entries(decisions).filter(([, d]) => d.decision).map(([reqId, d]) => ({
      requirement_id: reqId, decision: d.decision as 'confirmed' | 'confirmed_after_edit' | 'clarification_required' | 'rejected',
      registry_action: d.decision === 'rejected' ? undefined : (d.registry_action as 'create_new' | 'update_existing' | 'no_longer_applicable' | undefined),
      target_requirement_id: ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') ? d.target_requirement_id : undefined) as string | undefined,
      edited_content: d.decision === 'confirmed_after_edit' ? (d.edited_content as Record<string, unknown> | undefined) : undefined,
      clarification_note: d.decision === 'clarification_required' ? (d.clarification_note || undefined) : undefined,
      rejection_reason: d.decision === 'rejected' ? (d.rejection_reason || undefined) : undefined,
      comment: undefined,
    }));
    if (entries.length === 0) { message.warning('没有需要保存的决定'); return; }
    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const result = await saveDecisionsMutation.mutateAsync({ submission_id: submissionIdRef.current, decisions: entries as any });
      setSaveTime(dayjs().format('HH:mm:ss'));
      message.success(result.idempotent ? '决定已保存（幂等）' : `已保存 ${result.accepted_count} 条决定`);
    } catch (e: unknown) {
      if (e instanceof Error && e.message.includes('409')) { message.error('提交冲突，请重新保存'); submissionIdRef.current = uuidv4(); } else message.error('保存失败');
    }
  };

  const handleComplete = async () => {
    if (pendingCount > 0) { message.error(`还有 ${pendingCount} 条候选未完成审核`); return; }
    try { await handleSave(); } catch { /* continue */ }
    try {
      const result = await completeMutation.mutateAsync();
      message.success(`审核完成！已登记 ${result.create_new_count + result.update_existing_count + result.no_longer_applicable_count} 条需求`);
      if (result.failed_entries.length > 0) message.warning(`${result.failed_entries.length} 条登记失败`);
      onRefresh();
    } catch { message.error('完成审核失败'); }
  };

  if (rdLoading) return <LoadingState tip="加载审核详情…" />;
  if (!reviewDetail) return <EmptyState title="无法加载审核详情" />;

  const firstUndecidedId = candidates.find(c => !isDecisionComplete(decisions[c.requirement_id]))?.requirement_id;

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 13 }}>
        <span>已处理 <strong>{decidedCount}</strong> / {totalCount}{pendingCount > 0 && <span style={{ color: 'var(--rp-pending)', marginLeft: 8 }}>尚有 {pendingCount} 条未处理</span>}</span>
        {saveTime && <span style={{ color: 'var(--rp-hint)', fontSize: 12 }}>上次保存：{saveTime}</span>}
      </div>

      {candidates.map((candidate, idx) => {
        const d = getDecision(candidate.requirement_id);
        const complete = isDecisionComplete(d);
        const isFirstUndecided = candidate.requirement_id === firstUndecidedId;
        const defaultOpen = !d || (!complete && isFirstUndecided);

        return (
          <div key={candidate.requirement_id} id={`candidate-${candidate.requirement_id}`}>
            <Collapse ghost size="small" defaultActiveKey={defaultOpen ? [candidate.requirement_id] : []}
              items={[{ key: candidate.requirement_id,
                label: (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12, width: '100%' }}>
                    <span style={{ color: 'var(--rp-hint)', fontSize: 12, width: 28 }}>#{idx + 1}</span>
                    <Tag style={{ flexShrink: 0 }}>{label.requirementType(candidate.requirement_type)}</Tag>
                    <span style={{ fontWeight: 500, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{candidate.title}</span>
                    {d?.decision && <Tag color={d.decision === 'rejected' ? 'error' : d.decision === 'clarification_required' ? 'warning' : 'processing'}>{label.reviewDecision(d.decision)}</Tag>}
                    {complete ? <Tag color="success" style={{ fontSize: 11 }}>已完成</Tag> : d?.decision ? <Tag style={{ fontSize: 11, color: 'var(--rp-pending)' }}>未完成</Tag> : <Tag style={{ fontSize: 11, color: 'var(--rp-hint)' }}>待审核</Tag>}
                  </div>
                ),
                children: <CandidateReviewContent candidate={candidate} decision={d} onDecisionChange={(patch) => setDecision(candidate.requirement_id, patch)} projectId={projectId} workOrderId={workOrderId} />,
              }]}
              style={{ marginBottom: 8, border: '1px solid var(--rp-normal-border)', borderRadius: 8, backgroundColor: complete ? 'var(--rp-secondary-purple-bg)' : '#FFFFFF' }}
              expandIcon={({ isActive }) => <CaretRightOutlined rotate={isActive ? 90 : 0} />}
            />
          </div>
        );
      })}

      <div style={{ position: 'sticky', bottom: 0, backgroundColor: '#FFFFFF', borderTop: '1px solid var(--rp-normal-border)', padding: '16px 0', marginTop: 16, zIndex: 5, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 13 }}>已处理 {decidedCount} / {totalCount}{pendingCount > 0 && <span style={{ color: 'var(--rp-pending)', marginLeft: 8 }}>尚有 {pendingCount} 条未处理</span>}</span>
        <Space>
          <Button icon={<SaveOutlined />} onClick={handleSave} loading={saveDecisionsMutation.isPending}>保存当前审核</Button>
          <Button type="primary" icon={<CheckCircleOutlined />} onClick={handleComplete} loading={completeMutation.isPending} disabled={pendingCount > 0} title={pendingCount > 0 ? `还有 ${pendingCount} 条需求未完成审核` : undefined}>完成审核并提交</Button>
        </Space>
      </div>
    </div>
  );
}

function CandidateReviewContent({ candidate, decision: d, onDecisionChange, projectId }: { candidate: AICandidateItem; decision?: { decision: string; registry_action: string | null; target_requirement_id: string | null; edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string }; onDecisionChange: (patch: Partial<{ decision: string; registry_action: string | null; target_requirement_id: string | null; edited_content: Record<string, unknown> | null; clarification_note: string; rejection_reason: string }>) => void; projectId: string; workOrderId: string }) {
  const { data: existingReqs } = useRequirements(projectId);
  const reqOptions = (existingReqs ?? []).map(r => ({ value: r.id, label: `${r.title || r.id.slice(0, 8)} (v${r.current_version})` }));

  return (
    <div style={{ padding: '12px 0' }}>
      <div style={{ marginBottom: 16 }}>
        <div style={{ fontWeight: 500, fontSize: 13, marginBottom: 8, color: 'var(--rp-title)' }}>审核决定</div>
        <Radio.Group value={d?.decision || undefined} onChange={e => { const v = e.target.value; onDecisionChange({ decision: v, registry_action: v === 'rejected' ? null : (d?.registry_action ?? null), edited_content: v === 'confirmed_after_edit' ? (d?.edited_content ?? { title: candidate.title, requirement_type: candidate.requirement_type }) : null }); }} optionType="button" buttonStyle="solid" size="middle">
          <Radio.Button value="confirmed">{label.reviewDecision('confirmed')}</Radio.Button>
          <Radio.Button value="confirmed_after_edit">{label.reviewDecision('confirmed_after_edit')}</Radio.Button>
          <Radio.Button value="clarification_required">{label.reviewDecision('clarification_required')}</Radio.Button>
          <Radio.Button value="rejected">{label.reviewDecision('rejected')}</Radio.Button>
        </Radio.Group>
      </div>

      {d?.decision === 'confirmed_after_edit' && (
        <div style={{ marginBottom: 16, padding: 12, backgroundColor: '#FAFAFC', borderRadius: 6 }}>
          <div style={{ fontWeight: 500, fontSize: 13, marginBottom: 8 }}>编辑内容</div>
          <Form layout="vertical" size="small">
            <Form.Item label="标题" required><Input value={(d.edited_content as Record<string, string>)?.title || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), title: e.target.value } })} /></Form.Item>
            <Form.Item label="描述"><Input.TextArea value={(d.edited_content as Record<string, string>)?.description || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), description: e.target.value } })} rows={2} /></Form.Item>
            <Form.Item label="需求类型"><Select value={(d.edited_content as Record<string, string>)?.requirement_type || 'functional'} onChange={v => onDecisionChange({ edited_content: { ...(d.edited_content || {}), requirement_type: v } })} options={['functional', 'business_rule', 'permission', 'non_functional', 'data', 'integration'].map(t => ({ value: t, label: label.requirementType(t) }))} /></Form.Item>
            <Form.Item label="用户角色"><Input value={(d.edited_content as Record<string, string>)?.user_role || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), user_role: e.target.value } })} /></Form.Item>
            <Form.Item label="场景"><Input.TextArea value={(d.edited_content as Record<string, string>)?.scenario || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), scenario: e.target.value } })} rows={2} /></Form.Item>
            <Form.Item label="期望行为"><Input.TextArea value={(d.edited_content as Record<string, string>)?.expected_behavior || ''} onChange={e => onDecisionChange({ edited_content: { ...(d.edited_content || {}), expected_behavior: e.target.value } })} rows={2} /></Form.Item>
          </Form>
        </div>
      )}

      {d?.decision === 'clarification_required' && (
        <div style={{ marginBottom: 16 }}><Form.Item label="澄清说明" required help="该需求将记入需求登记表，并标记为待澄清。"><Input.TextArea value={d.clarification_note} onChange={e => onDecisionChange({ clarification_note: e.target.value })} rows={2} placeholder="说明需要澄清的内容…" maxLength={2000} /></Form.Item></div>
      )}

      {d?.decision === 'rejected' && (
        <div style={{ marginBottom: 16 }}><Form.Item label="驳回原因" required help="该候选只保留审核记录，不会写入需求登记表。"><Input.TextArea value={d.rejection_reason} onChange={e => onDecisionChange({ rejection_reason: e.target.value })} rows={2} placeholder="说明驳回原因…" maxLength={2000} /></Form.Item></div>
      )}

      {d?.decision && d.decision !== 'rejected' && (
        <div style={{ marginBottom: 16 }}>
          <div style={{ fontWeight: 500, fontSize: 13, marginBottom: 8, color: 'var(--rp-title)' }}>登记动作</div>
          <Radio.Group value={d.registry_action ?? undefined} onChange={e => onDecisionChange({ registry_action: e.target.value, target_requirement_id: null })} optionType="button" buttonStyle="solid" size="middle">
            <Radio.Button value="create_new">{label.registryAction('create_new')}</Radio.Button>
            <Radio.Button value="update_existing">{label.registryAction('update_existing')}</Radio.Button>
            <Radio.Button value="no_longer_applicable">{label.registryAction('no_longer_applicable')}</Radio.Button>
          </Radio.Group>
          {(d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && (
            <div style={{ marginTop: 12 }}><Form.Item label="目标需求" required><Select showSearch value={d.target_requirement_id ?? undefined} onChange={v => onDecisionChange({ target_requirement_id: v })} options={reqOptions} placeholder="搜索并选择需求…" filterOption={(input, option) => (option?.label as string)?.toLowerCase().includes(input.toLowerCase())} style={{ width: '100%' }} /></Form.Item></div>
          )}
          {d.registry_action === 'no_longer_applicable' && <Alert message="不会删除历史需求，将创建新的版本记录表示本版本不再适用。" type="info" showIcon style={{ marginTop: 8 }} />}
        </div>
      )}

      {!d?.decision && <div style={{ padding: '8px 0', color: 'var(--rp-secondary)', fontSize: 12 }}>请选择审核决定。AI 候选类型：{label.requirementType(candidate.requirement_type)}，状态：{candidate.status}</div>}
    </div>
  );
}

function RegistrationPhase({ projectId, workOrderId, wo }: { projectId: string; workOrderId: string; wo: WorkOrder }) {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { data: summary, isLoading } = useRegistrationResult(projectId, workOrderId);
  const retryMutation = useRetryRegistration(projectId, workOrderId);
  const { data: reviewDetail } = useReviewDetail(projectId, workOrderId);
  if (isLoading) return <LoadingState tip="加载登记结果…" />;
  const isFailed = wo.status === 'registration_failed';
  return (
    <div>
      {isFailed && <Alert type="error" message="部分需求登记失败" description="人工审核结果已保留，以下需求未能成功登记。您可以重试登记。" showIcon style={{ marginBottom: 16 }} />}
      {wo.status === 'completed' && <Alert type="success" message="已记入需求登记表" description="所有需求已成功登记。" showIcon style={{ marginBottom: 16 }} />}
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
          {reviewDetail?.saved_decisions && reviewDetail.saved_decisions.length > 0 && (
            <Table dataSource={reviewDetail.saved_decisions} rowKey="requirement_id" size="small" pagination={false} style={{ marginBottom: 16 }}
              columns={[
                { title: '候选', dataIndex: 'requirement_id', key: 'id', ellipsis: true, render: (v: string) => v.slice(0, 8) + '…' },
                { title: '决定', dataIndex: 'decision', key: 'decision', width: 120, render: (v: string) => label.reviewDecision(v) },
                { title: '登记动作', dataIndex: 'registry_action', key: 'action', width: 140, render: (v: string | null) => v ? label.registryAction(v) : '—' },
                { title: '目标需求', dataIndex: 'target_requirement_id', key: 'target', width: 180, ellipsis: true, render: (v: string | null) => v ? v.slice(0, 8) + '…' : '—' },
              ]}
            />
          )}
        </>
      )}
      <Divider />
      <Space>
        {isFailed && <Button type="primary" icon={<ReloadOutlined />} onClick={async () => { try { await retryMutation.mutateAsync(); message.success('重新登记成功'); } catch { message.error('重试失败'); } }} loading={retryMutation.isPending}>重新记入需求登记表</Button>}
        <Button onClick={() => navigate('/requirements')}>查看需求登记表</Button>
        <Button onClick={() => navigate('/work-orders')}>返回工作单列表</Button>
      </Space>
    </div>
  );
}
