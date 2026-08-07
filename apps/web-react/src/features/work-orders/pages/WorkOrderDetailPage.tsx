import { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import {
  Button, Steps, Form, Input, Card, Tag, Space, Table, Alert,
  Divider, Descriptions, App, Spin, Row, Col, Statistic, Select,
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
import { useWorkOrderLifecycle, usePreviousVersionRef, useReReview, useVoidWorkOrder } from '../lifecycle-hooks';
import { useRequestId, requireWriteContext, WriteBlockedError, classifyConflict } from '../write-context';
import { useUpdateAIResults } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { ErrorState } from '@/components/ErrorState';
import { EmptyState } from '@/components/EmptyState';
import { StatusTag } from '@/components/StatusTag';
import { label } from '@/lib/labels';
import type { WorkOrder, AIReviewDetail, AICandidateItem } from '../schemas';
import dayjs from 'dayjs';
import {
  DecisionRadioCards, RegistryActionSelect, TargetRequirementSelect,
  AISuggestedTypeTag, FinalTypeSelect, RequirementTypeFields, VALID_FINAL_TYPES,
} from '../components/ReviewDecisionCards';

const { Text } = Typography;
const PHASE_ORDER = ['document_preparation', 'ai_review', 'human_review', 'requirement_registration'];

function isDecisionComplete(d: { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null } | undefined): boolean {
  if (!d || !d.decision) return false;
  switch (d.decision) {
    case 'confirmed':
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    case 'confirmed_after_edit': {
      const ec = d.edited_content as Record<string, string> | null;
      if (!ec || !ec.title?.trim()) return false;
      // Must have a valid final type
      const finalType = ec.requirement_type;
      if (!finalType || !(VALID_FINAL_TYPES as readonly string[]).includes(finalType)) return false;
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    }
    case 'clarification_required':
      return !!(d.clarification_note?.trim());
    case 'rejected':
      return !!(d.rejection_reason?.trim());
    default:
      return false;
  }
}

const VALID_RETURN_PREFIXES = ['/requirements/', '/work-orders', '/documents', '/ai-reviews', '/human-reviews', '/evaluation', '/projects'];

/**
 * Returns 1-based display indices of new (unsaved) decisions that are selected
 * but incomplete—e.g. "confirmed" without a registry_action.
 * Used to warn the user before saving.
 */
export function getIncompleteNewDecisionIndices(
  decisions: Record<string, { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null }>,
  savedRequirementIds: Set<string>,
  candidateOrder: string[],
): number[] {
  const result: number[] = [];
  candidateOrder.forEach((reqId, idx) => {
    if (savedRequirementIds.has(reqId)) return; // already saved — skip
    const d = decisions[reqId];
    if (!d || !d.decision) return;              // no decision selected — skip
    if (!isDecisionComplete(d)) {
      result.push(idx + 1); // 1-based display index
    }
  });
  return result;
}

function resolveReturnContext(locationState: unknown): { label: string; path: string; isValid: boolean } {
  const DEFAULT = { label: '返回工作单列表', path: '/work-orders', isValid: false };
  if (!locationState || typeof locationState !== 'object') return DEFAULT;
  const s = locationState as Record<string, unknown>;
  const returnTo = typeof s.returnTo === 'string' ? s.returnTo : null;
  const returnLabel = typeof s.returnLabel === 'string' ? s.returnLabel : null;
  if (!returnTo || !returnLabel) return DEFAULT;
  // Validate: must start with an internal app path prefix, no external URLs
  const isValid = VALID_RETURN_PREFIXES.some((prefix) => returnTo.startsWith(prefix))
    && !returnTo.includes('//') && !returnTo.startsWith('http');
  if (!isValid) return DEFAULT;
  return { label: returnLabel, path: returnTo, isValid: true };
}

export function WorkOrderDetailPage() {
  const { workOrderId } = useParams<{ workOrderId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const { message } = App.useApp();
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;
  const { data: wo, isLoading, isError, error, refetch } = useWorkOrder(projectId, workOrderId);

  const returnCtx = resolveReturnContext(location.state);

  // ── Lifecycle ──
  const { data: lifecycle } = useWorkOrderLifecycle(projectId, workOrderId);
  const { data: prevVersionRef } = usePreviousVersionRef(projectId, workOrderId);

  const canEdit = lifecycle?.can_edit ?? false;
  const reReviewMutation = useReReview(projectId ?? '');
  const voidMutation = useVoidWorkOrder(projectId ?? '');

  useEffect(() => {
    if (!wo) return;
    const polling = new Set(['queued', 'running', 'ai_review_queued', 'ai_review_running', 'registration_in_progress', 'cancelling']);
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
  const { getRequestId, clearRequestId } = useRequestId();

  useEffect(() => {
    if (wo) setFormValues({ name: wo.name ?? '', original_requirement: wo.original_requirement ?? '', user_business_version: wo.user_business_version ?? '', background: wo.background ?? '', ai_review_goal: wo.ai_review_goal ?? '' });
  }, [wo]);

  if (!projectId || !workOrderId) return <ErrorState message="缺少项目或工作单参数" />;
  if (isLoading) return <LoadingState tip="加载工作单详情…" fullPage />;
  if (isError) return <ErrorState message={error instanceof Error ? error.message : '无法加载工作单'} onRetry={() => refetch()} />;
  if (!wo) return <EmptyState title="工作单不存在" />;

  const currentStep = PHASE_ORDER.indexOf(wo.phase);

  // Phase 10B1: long-lived edit lock is temporarily disabled.
  // Optimistic concurrency is enforced by row_version.
  const getConcurrency = () => {
    const ctx = requireWriteContext(lifecycle?.row_version, null, canEdit);
    return { expected_row_version: ctx.expectedRowVersion, lock_token: ctx.lockToken };
  };

  const handleSave = async () => {
    if (!formValues.name.trim() || !formValues.original_requirement.trim()) { message.warning('名称和原始需求不能为空'); return; }
    const fields = { name: formValues.name, original_requirement: formValues.original_requirement, user_business_version: formValues.user_business_version || undefined, background: formValues.background || undefined, ai_review_goal: formValues.ai_review_goal || undefined };
    const fingerprint = JSON.stringify(fields);
    try {
      const cc = getConcurrency();
      await saveMutation.mutateAsync({ fields, concurrency: { ...cc, request_id: getRequestId(fingerprint) } });
      clearRequestId();
      message.success('保存成功'); setEditMode(false);
    } catch (e: unknown) {
      if (e instanceof WriteBlockedError) { message.warning(e.message); return; }
      if (e instanceof Error) {
        const conflict = classifyConflict(e);
        message.error(conflict.userMessage);
        if (conflict.type === 'lock_conflict' || conflict.type === 'row_version_conflict') {
          setEditMode(false); refetch();
        }
      } else { message.error('保存失败'); }
    }
  };

  const handleStartReview = async () => {
    if (editMode) {
      const fields = { name: formValues.name, original_requirement: formValues.original_requirement, user_business_version: formValues.user_business_version || undefined, background: formValues.background || undefined, ai_review_goal: formValues.ai_review_goal || undefined };
      const fingerprint = JSON.stringify(fields);
      try {
        const cc = getConcurrency();
        await saveMutation.mutateAsync({ fields, concurrency: { ...cc, request_id: getRequestId(fingerprint) } });
        clearRequestId(); setEditMode(false);
      } catch (e: unknown) {
        if (e instanceof WriteBlockedError) { message.warning(e.message); return; }
        if (e instanceof Error) { message.error(classifyConflict(e).userMessage); return; }
        message.error('保存失败'); return;
      }
    }
    try { await startMutation.mutateAsync(); message.success('AI 评审已启动'); refetch(); } catch { message.error('启动失败'); }
  };

  const handleSubmitHuman = async () => {
    try { await submitMutation.mutateAsync(); message.success('已提交人工审核'); refetch(); } catch { message.error('提交失败'); }
  };

  const inPhase = (p: string) => wo.phase === p;
  const pastPhase = (p: string) => PHASE_ORDER.indexOf(wo.phase) > PHASE_ORDER.indexOf(p);
  // Readonly: not editable lifecycle, or locked by other session, or terminal status
  // Phase 10B1: long-lived edit lock is temporarily disabled.
  const isReadonly = !canEdit || wo.status === 'completed' || wo.status === 'cancelled';

  return (
    <div style={{ maxWidth: 1440, margin: '0 auto', width: '100%' }}>
      <div style={{ marginBottom: 20 }}>
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate(returnCtx.path)} style={{ padding: 0, marginBottom: 8, color: 'var(--rp-secondary)' }}>{returnCtx.label}</Button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <h2 style={{ margin: 0, color: 'var(--rp-title)', fontWeight: 600, fontSize: 20 }}>{wo.name}</h2>
          <StatusTag status={wo.status} />
        </div>
      </div>
      <Steps current={currentStep} size="small" items={PHASE_ORDER.map((p, i) => ({ title: label.workOrderPhase(p), status: (i < currentStep ? 'finish' : i === currentStep ? 'process' : 'wait') as 'finish' | 'process' | 'wait' }))} style={{ marginBottom: 24 }} />

      {/* ── Lifecycle Summary + Actions ── */}
      {lifecycle && (
        <div style={{
          padding: '12px 16px', backgroundColor: '#FAFAFC', borderRadius: 8,
          marginBottom: 16, display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap',
          border: '1px solid #EEEDF2',
        }}>
          <Space size={16} wrap>
            <span style={{ fontSize: 13 }}>
              <Text type="secondary">版本 </Text>
              <Text strong>v{lifecycle.workflow_version}</Text>
              {!lifecycle.is_latest_version && <Tag style={{ marginLeft: 6 }}>旧版本</Tag>}
              {lifecycle.is_current_effective_version && <Tag color="blue" style={{ marginLeft: 4 }}>当前有效</Tag>}
            </span>
            {lifecycle.source_work_order_id && prevVersionRef && (
              <Button type="link" size="small" onClick={() => navigate(`/work-orders/${lifecycle.source_work_order_id}`)} style={{ padding: 0 }}>
                上一版本：v{prevVersionRef.source_workflow_version}
              </Button>
            )}
            {!canEdit && (
              <Tag>{label.workOrderStatus(wo.status)}（只读）</Tag>
            )}
          </Space>
          <div style={{ flex: 1 }} />
          <Space size={8}>
            {lifecycle.can_re_review && (
              <Button
                size="small"
                onClick={() => {
                  const ok = window.confirm('将创建新的工作流版本。历史版本保持只读，新版本将引用上一版本。');
                  if (!ok) return;
                  reReviewMutation.mutateAsync(workOrderId!).then((newWo) => {
                    message.success(`已创建新版本 v${newWo.workflow_version}`);
                    navigate(`/work-orders/${newWo.id}`);
                  }).catch(() => message.error('重新评审失败'));
                }}
                loading={reReviewMutation.isPending}
              >
                重新评审
              </Button>
            )}
            {lifecycle.can_void && (
              <Button
                size="small"
                danger
                onClick={() => {
                  const statusText = wo.status === 'running' ? '本次工作单不会继续执行' : '本次工作单将被取消';
                  const ok = window.confirm(`取消后，${statusText}，当前正式需求基线不会发生变化。确定要取消吗？`);
                  if (!ok) return;
                  voidMutation.mutateAsync(workOrderId!).then(() => {
                    message.success(wo.status === 'running' ? '已请求取消' : '已取消');
                    refetch();
                  }).catch(() => message.error('取消失败'));
                }}
                loading={voidMutation.isPending}
              >
                {wo.status === 'running' ? '请求取消' : '取消'}
              </Button>
            )}
          </Space>
        </div>
      )}

      {/* Phase 10B1: long-lived edit lock is temporarily disabled. */}

      <Alert message="模拟 AI 结果，仅用于本地流程验证" type="info" showIcon style={{ marginBottom: 16 }} banner />

      {/* Phase 1 */}
      <Collapse ghost size="small" defaultActiveKey={inPhase('document_preparation') ? ['phase1'] : []}
        items={[{ key: 'phase1',
          label: <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}><span style={{ fontWeight: 600 }}>{label.workOrderPhase('document_preparation')}</span>{pastPhase('document_preparation') && <Tag color="success">已完成</Tag>}{inPhase('document_preparation') && <Text type="secondary">{wo.name}</Text>}</div>,
          children: (
            <Card styles={{ body: { padding: 20 } }}>
              {inPhase('document_preparation') && !editMode && (<><Descriptions column={1} size="small" style={{ marginBottom: 16 }}><Descriptions.Item label="名称">{wo.name}</Descriptions.Item>{wo.user_business_version && <Descriptions.Item label="业务版本">{wo.user_business_version}</Descriptions.Item>}<Descriptions.Item label="原始需求"><pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit', fontSize: 13 }}>{wo.original_requirement}</pre></Descriptions.Item>{wo.background && <Descriptions.Item label="背景">{wo.background}</Descriptions.Item>}{wo.ai_review_goal && <Descriptions.Item label="AI 评审目标">{wo.ai_review_goal}</Descriptions.Item>}</Descriptions><Space><Button icon={<EditOutlined />} onClick={() => setEditMode(true)} disabled={isReadonly}>编辑</Button><Button type="primary" icon={<ThunderboltOutlined />} onClick={handleStartReview} loading={startMutation.isPending} disabled={isReadonly}>提交并开始 AI 评审</Button></Space></>)}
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
              {(aiReviewDetail && aiReviewDetail.requirements.length > 0) && <ReadOnlyAIResults reviewDetail={aiReviewDetail} projectId={projectId} workOrderId={workOrderId ?? ''} canEdit={canEdit} lifecycle={lifecycle} onRefetch={async () => { await refetch(); }} />}
              {inPhase('ai_review') && (wo.status === 'completed' || wo.status === 'ai_review_pending_confirmation') && (<><Divider /><Button type="primary" icon={<SendOutlined />} onClick={handleSubmitHuman} loading={submitMutation.isPending}>提交人工审核</Button></>)}
            </Card>
          ),
        }]} />

      {/* Phase 3 */}
      {wo.phase === 'human_review' && (
        <Card title={<span style={{ fontWeight: 600 }}>{label.workOrderPhase('human_review')}</span>} styles={{ body: { padding: 20 } }}>
          <HumanReviewPhase projectId={projectId} workOrderId={workOrderId ?? ''} aiDetail={aiReviewDetail} lifecycle={lifecycle} onRefresh={async () => { await refetch(); }} />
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

function ReadOnlyAIResults({ reviewDetail, projectId, workOrderId, canEdit, lifecycle, onRefetch }: {
  reviewDetail: AIReviewDetail;
  projectId: string; workOrderId: string;
  canEdit: boolean;
  lifecycle: { row_version: number } | null | undefined;
  onRefetch: () => Promise<void>;
}) {
  const { message: msg } = App.useApp();
  const updateAIMutation = useUpdateAIResults(projectId, workOrderId);
  const [editingReqId, setEditingReqId] = useState<string | null>(null);
  const [editFormValues, setEditFormValues] = useState<Record<string, Record<string, string>>>({});

  if (reviewDetail.requirements.length === 0) return <EmptyState title="暂无候选需求" />;

  // Phase 10B1: long-lived edit lock is temporarily disabled.
  const canEditAI = canEdit;

  const handleSaveAIEdit = async (reqId: string) => {
    const formData = editFormValues[reqId];
    if (!formData) return;
    try {
      const cc = requireWriteContext(lifecycle?.row_version, null, canEdit);
      const updatedReqs = reviewDetail.requirements.map(r => {
        if (r.requirement_id === reqId) {
          return {
            requirement_id: reqId,
            title: formData.title || r.title,
            description: formData.description ?? r.description,
            requirement_type: formData.requirement_type || r.requirement_type,
            user_role: formData.user_role ?? r.user_role,
            scenario: formData.scenario ?? r.scenario,
            expected_behavior: formData.expected_behavior ?? r.expected_behavior,
            business_rules: r.business_rules,
            acceptance_criteria: r.acceptance_criteria,
            risk_level: r.risk_level,
            confidence: r.confidence,
            origin_key: r.origin_key,
            status: r.status,
            evidence: r.evidence,
          };
        }
        return r;
      });
      await updateAIMutation.mutateAsync({
        reviewRunId: reviewDetail.review_run_id,
        requirements: updatedReqs,
        concurrency: { expected_row_version: cc.expectedRowVersion, lock_token: cc.lockToken },
      });
      msg.success('AI 结果已保存');
      setEditingReqId(null);
      // Sync authoritative row_version: refetch WorkOrder detail
      await onRefetch();
    } catch (e: unknown) {
      if (e instanceof WriteBlockedError) { msg.warning(e.message); return; }
      if (e instanceof Error) { msg.error(classifyConflict(e).userMessage); } else { msg.error('保存失败'); }
    }
  };

  return (
    <Table dataSource={reviewDetail.requirements} rowKey="requirement_id" size="small" pagination={false}
      columns={[
        { title: '类型', dataIndex: 'requirement_type', key: 'type', width: 100, render: (v: string) => <Tag>{label.requirementType(v)}</Tag> },
        { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true },
        { title: '风险', dataIndex: 'risk_level', key: 'risk', width: 80, render: (v: string) => <Tag color={v === 'high' || v === 'critical' ? 'error' : v === 'medium' ? 'warning' : 'default'}>{label.risk(v)}</Tag> },
        { title: 'Evidence', dataIndex: 'evidence', key: 'ev', width: 80, render: (ev: unknown[]) => (ev ?? []).length },
        ...(canEditAI ? [{ title: '操作', key: 'actions', width: 80, render: (_: unknown, r: { requirement_id: string }) => (
          editingReqId === r.requirement_id
            ? <Space size={4}><Button size="small" type="primary" onClick={() => handleSaveAIEdit(r.requirement_id)} loading={updateAIMutation.isPending}>保存</Button><Button size="small" onClick={() => setEditingReqId(null)}>取消</Button></Space>
            : <Button size="small" onClick={() => { setEditingReqId(r.requirement_id); setEditFormValues(prev => ({ ...prev, [r.requirement_id]: {} })); }}>编辑</Button>
        )}] : []),
      ]}
      expandable={{ expandedRowRender: (r) => (
        <div style={{ padding: 12 }}>
          {editingReqId === r.requirement_id ? (
            <Form layout="vertical" size="small">
              <Form.Item label="标题"><Input value={editFormValues[r.requirement_id]?.title ?? r.title} onChange={e => setEditFormValues(prev => ({ ...prev, [r.requirement_id]: { ...prev[r.requirement_id], title: e.target.value } }))} /></Form.Item>
              <Form.Item label="描述"><Input.TextArea value={editFormValues[r.requirement_id]?.description ?? r.description ?? ''} onChange={e => setEditFormValues(prev => ({ ...prev, [r.requirement_id]: { ...prev[r.requirement_id], description: e.target.value } }))} rows={2} /></Form.Item>
              <Form.Item label="需求类型"><Select value={editFormValues[r.requirement_id]?.requirement_type ?? r.requirement_type} onChange={v => setEditFormValues(prev => ({ ...prev, [r.requirement_id]: { ...prev[r.requirement_id], requirement_type: v } }))} options={['functional','business_rule','permission','non_functional','data','integration'].map(t => ({ value: t, label: label.requirementType(t) }))} /></Form.Item>
              <Form.Item label="用户角色"><Input value={editFormValues[r.requirement_id]?.user_role ?? r.user_role ?? ''} onChange={e => setEditFormValues(prev => ({ ...prev, [r.requirement_id]: { ...prev[r.requirement_id], user_role: e.target.value } }))} /></Form.Item>
              <Form.Item label="场景"><Input.TextArea value={editFormValues[r.requirement_id]?.scenario ?? r.scenario ?? ''} onChange={e => setEditFormValues(prev => ({ ...prev, [r.requirement_id]: { ...prev[r.requirement_id], scenario: e.target.value } }))} rows={2} /></Form.Item>
              <Form.Item label="期望行为"><Input.TextArea value={editFormValues[r.requirement_id]?.expected_behavior ?? r.expected_behavior ?? ''} onChange={e => setEditFormValues(prev => ({ ...prev, [r.requirement_id]: { ...prev[r.requirement_id], expected_behavior: e.target.value } }))} rows={2} /></Form.Item>
            </Form>
          ) : (
            <>
              <Descriptions size="small" column={2}>
                <Descriptions.Item label="描述" span={2}>{r.description || '—'}</Descriptions.Item>
                <Descriptions.Item label="用户角色">{r.user_role || '—'}</Descriptions.Item>
                <Descriptions.Item label="场景">{r.scenario || '—'}</Descriptions.Item>
                <Descriptions.Item label="业务规则" span={2}>{r.business_rules.length > 0 ? r.business_rules.map((br, i) => <Tag key={i}>{br}</Tag>) : '—'}</Descriptions.Item>
                <Descriptions.Item label="验收标准" span={2}>{r.acceptance_criteria.length > 0 ? r.acceptance_criteria.map((a, i) => <div key={i}>• {a}</div>) : '—'}</Descriptions.Item>
              </Descriptions>
              {r.evidence.length > 0 && (<><Divider style={{ margin: '8px 0' }} /><strong style={{ fontSize: 12 }}>Evidence ({r.evidence.length})</strong>{r.evidence.map(ev => (<div key={ev.evidence_id} style={{ marginTop: 6, padding: '6px 10px', backgroundColor: 'var(--rp-secondary-purple-bg)', borderRadius: 6, fontSize: 12 }}><div style={{ color: 'var(--rp-hint)' }}>{ev.reference}</div><div>{ev.text_snippet}</div></div>))}</>)}
            </>
          )}
        </div>
      )}}
    />
  );
}

function HumanReviewPhase({ projectId, workOrderId, aiDetail, lifecycle, onRefresh }: {
  projectId: string; workOrderId: string; aiDetail: AIReviewDetail | undefined;
  lifecycle: { row_version: number; can_edit: boolean } | null | undefined;
  onRefresh: () => Promise<void>;
}) {
  const { message } = App.useApp();
  const { data: reviewDetail, isLoading: rdLoading } = useReviewDetail(projectId, workOrderId);
  const saveDecisionsMutation = useSaveReviewDecisions(projectId, workOrderId);
  const completeMutation = useCompleteReview(projectId, workOrderId);

  // Phase 10B1: long-lived edit lock is temporarily disabled.
  // Optimistic concurrency is enforced by row_version.
  const getReviewConcurrency = () => {
    const ctx = requireWriteContext(lifecycle?.row_version, null, lifecycle?.can_edit ?? false);
    return { expected_row_version: ctx.expectedRowVersion, lock_token: ctx.lockToken };
  };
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
    const savedIds = new Set((reviewDetail?.saved_decisions ?? []).map(sd => sd.requirement_id));
    const entries = Object.entries(decisions).filter(([, d]) => d.decision).filter(([reqId]) => !savedIds.has(reqId)).map(([reqId, d]) => ({
      requirement_id: reqId, decision: d.decision as 'confirmed' | 'confirmed_after_edit' | 'clarification_required' | 'rejected',
      registry_action: d.decision === 'rejected' ? undefined : (d.registry_action as 'create_new' | 'update_existing' | 'no_longer_applicable' | undefined),
      target_requirement_id: ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') ? d.target_requirement_id : undefined) as string | undefined,
      edited_content: d.decision === 'confirmed_after_edit' ? (d.edited_content as Record<string, unknown> | undefined) : undefined,
      clarification_note: d.decision === 'clarification_required' ? (d.clarification_note || undefined) : undefined,
      rejection_reason: d.decision === 'rejected' ? (d.rejection_reason || undefined) : undefined,
      comment: undefined,
    }));
    // Block if any new decisions are incomplete (e.g. confirmed without registry_action)
    const candidateOrder = (aiDetail?.requirements ?? []).map(c => c.requirement_id);
    const incomplete = getIncompleteNewDecisionIndices(decisions, savedIds, candidateOrder);
    if (incomplete.length > 0) {
      const labels = incomplete.map(i => `第 ${i} 条`).join('、');
      message.warning(`${labels}审核决定未完成：请选择登记方式`);
      return;
    }
    if (entries.length === 0) { message.warning('没有需要保存的决定'); return; }
    // Hard guard: block request if write context is invalid
    let cc: { expected_row_version: number; lock_token: string };
    try { cc = getReviewConcurrency(); } catch (e: unknown) {
      if (e instanceof WriteBlockedError) { message.warning(e.message); } else { message.error('无法保存'); }
      return;
    }
    try {
      const result = await saveDecisionsMutation.mutateAsync({
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        request: { submission_id: submissionIdRef.current, decisions: entries as any },
        concurrency: cc,
      });
      setSaveTime(dayjs().format('HH:mm:ss'));
      message.success(result.idempotent ? '决定已保存（幂等）' : `已保存 ${result.accepted_count} 条决定`);
      // Sync authoritative row_version: refetch WorkOrder detail
      // (review decisions response does not include row_version)
      await onRefresh();
    } catch (e: unknown) {
      if (e instanceof Error) {
        const conflict = classifyConflict(e);
        if (conflict.type === 'submission_id_conflict') {
          message.error(conflict.userMessage);
          submissionIdRef.current = uuidv4();
        } else {
          message.error(conflict.userMessage);
        }
      } else { message.error('保存失败'); }
    }
  };

  const handleComplete = async () => {
    if (pendingCount > 0) { message.error(`还有 ${pendingCount} 条候选未完成审核`); return; }
    // Only save if there are unsaved decisions; skip save to avoid misleading
    // "没有需要保存的决定" warning when all decisions were already persisted.
    const savedIds = new Set((reviewDetail?.saved_decisions ?? []).map(sd => sd.requirement_id));
    const hasUnsaved = Object.keys(decisions).some(reqId => decisions[reqId]?.decision && !savedIds.has(reqId));
    if (hasUnsaved) {
      try { await handleSave(); } catch { /* continue */ }
    }
    try {
      const result = await completeMutation.mutateAsync();
      message.success(`审核完成！已登记 ${result.create_new_count + result.update_existing_count + result.no_longer_applicable_count} 条需求`);
      if (result.failed_entries.length > 0) message.warning(`${result.failed_entries.length} 条登记失败`);
      // Sync authoritative row_version + lifecycle after completion
      await onRefresh();
    } catch { message.error('完成审核失败'); }
  };

  // Compute which cards start expanded (derived state, safe before hooks)
  const firstUndecidedId = candidates.find(c => !isDecisionComplete(decisions[c.requirement_id]))?.requirement_id;

  // Manage which candidate cards are expanded (HOOK — before any early return)
  const [expandedCards, setExpandedCards] = useState<Set<string>>(() => {
    const initial = new Set<string>();
    for (const c of candidates) {
      const d = decisions[c.requirement_id];
      if (!d || (!isDecisionComplete(d) && c.requirement_id === firstUndecidedId)) {
        initial.add(c.requirement_id);
      }
    }
    return initial;
  });

  const toggleExpanded = useCallback((reqId: string) => {
    setExpandedCards(prev => {
      const next = new Set(prev);
      if (next.has(reqId)) next.delete(reqId); else next.add(reqId);
      return next;
    });
  }, []);

  if (rdLoading) return <LoadingState tip="加载审核详情…" />;
  if (!reviewDetail) return <EmptyState title="无法加载审核详情" />;

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 13 }}>
        <span>已处理 <strong>{decidedCount}</strong> / {totalCount}{pendingCount > 0 && <span style={{ color: 'var(--rp-pending)', marginLeft: 8 }}>尚有 {pendingCount} 条未处理</span>}</span>
        {saveTime && <span style={{ color: 'var(--rp-hint)', fontSize: 12 }}>上次保存：{saveTime}</span>}
      </div>

      {candidates.map((candidate, idx) => {
        const d = getDecision(candidate.requirement_id);
        const complete = isDecisionComplete(d);
        const expanded = expandedCards.has(candidate.requirement_id);

        return (
          <div key={candidate.requirement_id} id={`candidate-${candidate.requirement_id}`} style={{ marginBottom: 20 }}>
            <div style={{
              border: '1.5px solid var(--rp-normal-border)',
              borderRadius: 12,
              boxShadow: '0 1px 3px rgba(16, 24, 40, 0.04)',
              overflow: 'hidden',
              backgroundColor: '#FFFFFF',
            }}>
              {/* ═══ Header ═══ */}
              <button
                type="button"
                id={`candidate-header-${candidate.requirement_id}`}
                onClick={() => toggleExpanded(candidate.requirement_id)}
                aria-expanded={expanded}
                aria-controls={`candidate-body-${candidate.requirement_id}`}
                style={{
                  display: 'flex', alignItems: 'center', gap: 12, width: '100%',
                  padding: '14px 18px',
                  backgroundColor: '#F8F6FF',
                  cursor: 'pointer',
                  border: 0,
                  borderLeft: '3px solid var(--rp-brand)',
                  borderBottom: expanded ? '1px solid #ECEBF3' : '1px solid transparent',
                  userSelect: 'none',
                  margin: 0,
                  appearance: 'none',
                  font: 'inherit',
                  color: 'inherit',
                  textAlign: 'left',
                  outline: '2px solid transparent',
                  outlineOffset: -2,
                }}
                onFocus={e => { (e.currentTarget as HTMLButtonElement).style.outlineColor = 'var(--rp-brand)'; }}
                onBlur={e => { (e.currentTarget as HTMLButtonElement).style.outlineColor = 'transparent'; }}
              >
                <CaretRightOutlined rotate={expanded ? 90 : 0} style={{ color: 'var(--rp-brand)', fontSize: 12, flexShrink: 0, transition: 'transform 0.2s' }} aria-hidden="true" />
                <span style={{ color: 'var(--rp-hint)', fontSize: 12, width: 26, flexShrink: 0 }}>#{idx + 1}</span>
                <Tag style={{ flexShrink: 0 }}>{label.requirementType(candidate.requirement_type)}</Tag>
                <span style={{ fontWeight: 600, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: 14, color: 'var(--rp-title)' }}>{candidate.title}</span>
                {d?.decision && <Tag color={d.decision === 'rejected' ? 'error' : d.decision === 'clarification_required' ? 'warning' : 'processing'}>{label.reviewDecision(d.decision)}</Tag>}
                {complete
                  ? <Tag color="success" style={{ fontSize: 11 }}>已完成</Tag>
                  : d?.decision
                    ? <Tag style={{ fontSize: 11, color: 'var(--rp-pending)', borderColor: 'var(--rp-pending)' }}>未完成</Tag>
                    : <Tag style={{ fontSize: 11, color: 'var(--rp-hint)' }}>待审核</Tag>}
              </button>

              {/* ═══ Body — white background ═══ */}
              {expanded && (
                <div
                  id={`candidate-body-${candidate.requirement_id}`}
                  role="region"
                  aria-labelledby={`candidate-header-${candidate.requirement_id}`}
                  style={{ backgroundColor: '#FFFFFF' }}
                >
                  <CandidateReviewContent candidate={candidate} decision={d} onDecisionChange={(patch) => setDecision(candidate.requirement_id, patch)} projectId={projectId} workOrderId={workOrderId} />
                </div>
              )}
            </div>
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
  const ec = (d?.edited_content ?? {}) as Record<string, string>;

  const handleDecisionChange = (v: string) => {
    if (v === 'confirmed') {
      onDecisionChange({ decision: v, registry_action: d?.registry_action ?? null, edited_content: null });
    } else if (v === 'confirmed_after_edit') {
      onDecisionChange({
        decision: v,
        registry_action: d?.registry_action ?? null,
        edited_content: d?.edited_content ?? {
          title: candidate.title,
          description: candidate.description ?? '',
          requirement_type: candidate.requirement_type === 'clarification' ? '' : candidate.requirement_type,
          user_role: '',
          scenario: '',
          expected_behavior: '',
          business_rules: [],
          acceptance_criteria: [],
          risk_level: 'medium',
          confidence: null,
        },
      });
    } else if (v === 'clarification_required') {
      onDecisionChange({ decision: v, registry_action: null, edited_content: null });
    } else if (v === 'rejected') {
      onDecisionChange({ decision: v, registry_action: null, edited_content: null });
    }
  };

  const aiType = candidate.requirement_type;
  const finalType = d?.decision === 'confirmed_after_edit' ? (ec.requirement_type || '') : (d?.decision === 'confirmed' ? aiType : '');
  const finalTypeChanged = d?.decision === 'confirmed_after_edit' && finalType && finalType !== aiType;

  return (
    <div style={{ padding: '20px 20px 24px' }}>
      {/* ═══ Section 1: AI 候选摘要 — plain section, no card ═══ */}
      <div style={{ marginBottom: 24 }}>
        <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 10, color: 'var(--rp-title)' }}>AI 候选摘要</div>
        <div style={{ marginBottom: 10 }}>
          <AISuggestedTypeTag type={aiType} />
        </div>
        {candidate.description ? (
          <div style={{
            padding: '10px 14px',
            backgroundColor: '#F9FAFB',
            borderRadius: 6,
            fontSize: 13,
            color: 'var(--rp-body)',
            lineHeight: 1.65,
          }}>
            {candidate.description.slice(0, 300)}
          </div>
        ) : (
          <div style={{ fontSize: 13, color: 'var(--rp-hint)' }}>（无摘要）</div>
        )}
      </div>

      <Divider style={{ margin: '0 0 24px', borderColor: '#F0F1F3' }} />

      {/* ═══ Section 2: 审核结论 — Radio Cards only, no outer wrapping card ═══ */}
      <div style={{ marginBottom: 28 }}>
        <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 14, color: 'var(--rp-title)' }}>审核结论</div>
        <DecisionRadioCards value={d?.decision} onChange={handleDecisionChange} />
      </div>

      {/* ═══ Section 3: 动态内容（按结论条件展示） ═══ */}

      {/* === confirmed === */}
      {d?.decision === 'confirmed' && (
        <div style={{ marginBottom: 24 }}>
          <div style={{
            padding: '14px 16px',
            backgroundColor: 'var(--rp-secondary-purple-bg)',
            borderRadius: 6,
            marginBottom: 14,
          }}>
            <AISuggestedTypeTag type={aiType} />
            <div style={{ fontSize: 12, color: 'var(--rp-secondary)', marginTop: 6 }}>最终需求类型与 AI 建议类型一致</div>
            {aiType === 'clarification' && (
              <Alert message="旧数据中 AI 建议类型为「待澄清项」，请使用「修改后确认」选择有效类型。" type="warning" showIcon style={{ marginTop: 10 }} />
            )}
          </div>
          <div style={{ fontSize: 13, color: 'var(--rp-secondary)', marginBottom: 8 }}>
            当前 AI 内容只读。如需修改需求内容或类型，请点击下方操作。
          </div>
          <Button type="link" size="small" onClick={() => handleDecisionChange('confirmed_after_edit')} style={{ padding: 0 }}>
            修改需求内容或类型
          </Button>
        </div>
      )}

      {/* === confirmed_after_edit === */}
      {d?.decision === 'confirmed_after_edit' && (
        <div style={{ marginBottom: 24 }}>
          {/* AI type + final type selector — inline, not a card */}
          <div style={{ marginBottom: 20 }}>
            <AISuggestedTypeTag type={aiType} />
            <div style={{ marginTop: 14 }}>
              <FinalTypeSelect
                value={finalType}
                onChange={v => onDecisionChange({ edited_content: { ...(d.edited_content || {}), requirement_type: v } })}
                aiSuggestedType={aiType}
              />
            </div>
          </div>

          {/* Edit form — flat section with light bg, no card border */}
          {finalType && (VALID_FINAL_TYPES as readonly string[]).includes(finalType) ? (
            <div style={{
              padding: '18px 16px 4px',
              backgroundColor: '#FAFAFC',
              borderRadius: 6,
              marginBottom: 0,
            }}>
              <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 14, color: 'var(--rp-title)' }}>
                编辑需求内容
              </div>
              {finalTypeChanged && (
                <Alert message="最终需求类型已由人工审核调整。" type="info" showIcon style={{ marginBottom: 14 }} />
              )}
              <RequirementTypeFields
                finalType={finalType}
                editedContent={d.edited_content || {}}
                onFieldChange={(patch) => onDecisionChange({ edited_content: { ...(d.edited_content || {}), ...patch } })}
              />
            </div>
          ) : (
            <Alert message="请选择一个有效的最终需求类型。" type="warning" showIcon />
          )}
        </div>
      )}

      {/* === clarification_required === */}
      {d?.decision === 'clarification_required' && (
        <div style={{ marginBottom: 24 }}>
          <div style={{
            padding: '16px 16px 4px',
            backgroundColor: '#FFF9F0',
            borderRadius: 6,
            border: '1px solid #FEE4C2',
          }}>
            <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 12, color: 'var(--rp-title)' }}>待澄清问题</div>
            <Form.Item required help="该需求将记入需求登记表，并标记为待澄清。" style={{ marginBottom: 8 }}>
              <Input.TextArea value={d.clarification_note} onChange={e => onDecisionChange({ clarification_note: e.target.value })} rows={3} placeholder="说明需要澄清的问题…" maxLength={2000} />
            </Form.Item>
          </div>
        </div>
      )}

      {/* === rejected === */}
      {d?.decision === 'rejected' && (
        <div style={{ marginBottom: 24 }}>
          <div style={{
            padding: '16px 16px 4px',
            backgroundColor: '#FFF7F7',
            borderRadius: 6,
            border: '1px solid #FEE2E2',
          }}>
            <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 12, color: 'var(--rp-title)' }}>驳回原因</div>
            <Form.Item required help="该候选只保留审核记录，不会写入需求登记表。" style={{ marginBottom: 8 }}>
              <Input.TextArea value={d.rejection_reason} onChange={e => onDecisionChange({ rejection_reason: e.target.value })} rows={3} placeholder="说明驳回原因…" maxLength={2000} />
            </Form.Item>
          </div>
        </div>
      )}

      {/* Section 4: Registry Action — flat section, no card container */}
      {d?.decision && (d.decision === 'confirmed' || d.decision === 'confirmed_after_edit') && (
        <>
          <Divider style={{ margin: '0 0 20px', borderColor: '#F0F1F3' }} />
          <div style={{ marginBottom: 0 }}>
            <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 12, color: 'var(--rp-title)' }}>登记方式</div>
            <RegistryActionSelect
              value={d.registry_action}
              onChange={v => onDecisionChange({ registry_action: v, target_requirement_id: null })}
            />

            {(d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && (
              <TargetRequirementSelect
                value={d.target_requirement_id}
                onChange={v => onDecisionChange({ target_requirement_id: v })}
                options={reqOptions}
                fieldLabel={d.registry_action === 'update_existing' ? '需要更新的正式需求' : '需要标记为不再适用的正式需求'}
                placeholder={d.registry_action === 'update_existing' ? '搜索并选择要更新的需求…' : '搜索并选择要标记的需求…'}
              />
            )}

            {d.registry_action === 'no_longer_applicable' && (
              <Alert message="不会删除历史需求，系统将创建新的需求版本记录。" type="info" showIcon style={{ marginTop: 12 }} />
            )}
          </div>
        </>
      )}

      {/* No decision yet — subtle hint, not a card */}
      {!d?.decision && (
        <div style={{
          padding: '14px 16px',
          backgroundColor: '#FAFAFC',
          borderRadius: 6,
          textAlign: 'center',
          color: 'var(--rp-secondary)',
          fontSize: 13,
        }}>
          请选择审核结论。AI 建议需求类型：{aiType === 'clarification' ? '待澄清项（历史数据）' : label.requirementType(aiType)}
        </div>
      )}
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
