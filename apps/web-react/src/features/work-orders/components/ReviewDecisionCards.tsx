/**
 * Human review decision UI components:
 * - DecisionRadioCards: 4-card radio group for review decisions
 * - RegistryActionSelect: conditional Select for registry action
 * - RequirementTypeFields: dynamic fields based on selected requirement type
 */
import { Radio, Row, Col, Select, Form, Input, Tag, Space, Alert, Typography } from 'antd';
import { label } from '@/lib/labels';

const { Text } = Typography;

// ── Decision Card Options ──

interface DecisionOption {
  value: string;
  title: string;
  description: string;
}

const DECISION_OPTIONS: DecisionOption[] = [
  { value: 'confirmed', title: '确认', description: '保留当前 AI 生成的需求内容和建议类型。' },
  { value: 'confirmed_after_edit', title: '修改后确认', description: '调整需求内容、需求类型或相关信息后确认。' },
  { value: 'clarification_required', title: '待澄清', description: '记录需要进一步确认的问题，并作为待澄清需求进入登记表。' },
  { value: 'rejected', title: '驳回', description: '只保留审核记录，不写入需求登记表。' },
];

interface DecisionRadioCardsProps {
  value?: string;
  onChange: (value: string) => void;
}

export function DecisionRadioCards({ value, onChange }: DecisionRadioCardsProps) {
  return (
    <Radio.Group value={value || undefined} onChange={e => onChange(e.target.value)} style={{ width: '100%' }}>
      <Row gutter={[14, 14]}>
        {DECISION_OPTIONS.map(opt => {
          const selected = value === opt.value;
          return (
            <Col xs={24} sm={12} key={opt.value}>
              <label
                style={{
                  display: 'flex', alignItems: 'flex-start', gap: 12, padding: '14px 16px',
                  border: selected ? '2px solid var(--rp-brand)' : '1.5px solid var(--rp-normal-border)',
                  borderRadius: 10, cursor: 'pointer', width: '100%',
                  backgroundColor: selected ? 'var(--rp-secondary-purple-bg)' : '#FFFFFF',
                  boxShadow: selected ? '0 2px 8px rgba(127, 86, 217, 0.10)' : 'none',
                  transition: 'border-color 0.2s, background-color 0.2s, box-shadow 0.2s',
                  margin: 0,
                }}
                onMouseEnter={e => {
                  const el = e.currentTarget as HTMLElement;
                  if (!selected) { el.style.borderColor = 'var(--rp-purple-border)'; el.style.backgroundColor = '#FCFAFF'; }
                }}
                onMouseLeave={e => {
                  const el = e.currentTarget as HTMLElement;
                  if (!selected) { el.style.borderColor = 'var(--rp-normal-border)'; el.style.backgroundColor = '#FFFFFF'; }
                }}
              >
                <Radio value={opt.value} style={{ marginTop: 2, flexShrink: 0 }} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 14, color: selected ? 'var(--rp-brand)' : 'var(--rp-title)', marginBottom: 4, transition: 'color 0.2s' }}>
                    {opt.title}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--rp-secondary)', lineHeight: 1.6 }}>
                    {opt.description}
                  </div>
                </div>
              </label>
            </Col>
          );
        })}
      </Row>
    </Radio.Group>
  );
}

// ── Registry Action Select ──

interface RegistryActionSelectProps {
  value?: string | null;
  onChange: (value: string | null) => void;
}

export function RegistryActionSelect({ value, onChange }: RegistryActionSelectProps) {
  return (
    <Form.Item label="登记方式" style={{ marginBottom: 0 }}>
      <Select
        value={value || undefined}
        onChange={v => onChange(v)}
        placeholder="请选择如何记入需求登记表"
        options={[
          { value: 'create_new', label: label.registryAction('create_new') },
          { value: 'update_existing', label: label.registryAction('update_existing') },
          { value: 'no_longer_applicable', label: label.registryAction('no_longer_applicable') },
        ]}
        style={{ width: '100%', maxWidth: 400 }}
      />
    </Form.Item>
  );
}

// ── Target Requirement Search Select ──

interface TargetRequirementSelectProps {
  value?: string | null;
  onChange: (value: string | null) => void;
  options: { value: string; label: string }[];
  fieldLabel: string;
  placeholder: string;
}

export function TargetRequirementSelect({ value, onChange, options, fieldLabel, placeholder }: TargetRequirementSelectProps) {
  return (
    <Form.Item label={fieldLabel} required style={{ marginTop: 12, marginBottom: 0 }}>
      <Select
        showSearch
        value={value || undefined}
        onChange={v => onChange(v)}
        options={options}
        placeholder={placeholder}
        filterOption={(input, option) => (option?.label as string)?.toLowerCase().includes(input.toLowerCase())}
        style={{ width: '100%', maxWidth: 560 }}
      />
    </Form.Item>
  );
}

// ── AI Suggested Type Tag ──

export function AISuggestedTypeTag({ type }: { type: string }) {
  const isOldClarification = type === 'clarification';
  return (
    <Space size={4}>
      <Text type="secondary" style={{ fontSize: 12 }}>AI 建议需求类型：</Text>
      <Tag>{isOldClarification ? '待澄清项（历史数据）' : label.requirementType(type)}</Tag>
    </Space>
  );
}

// ── Requirement Type Fields (dynamic per type) ──

const VALID_FINAL_TYPES = ['functional', 'business_rule', 'non_functional', 'permission', 'data', 'integration'] as const;

interface RequirementTypeFieldsProps {
  finalType: string;
  editedContent: Record<string, unknown>;
  onFieldChange: (patch: Record<string, unknown>) => void;
}

export function RequirementTypeFields({ finalType, editedContent, onFieldChange }: RequirementTypeFieldsProps) {
  const ec = editedContent as Record<string, string>;
  const commonFields = (
    <>
      <Form.Item label="标题" required style={{ marginBottom: 12 }}>
        <Input value={ec.title || ''} onChange={e => onFieldChange({ title: e.target.value })} maxLength={200} />
      </Form.Item>
      <Form.Item label="描述" style={{ marginBottom: 12 }}>
        <Input.TextArea value={ec.description || ''} onChange={e => onFieldChange({ description: e.target.value })} rows={2} />
      </Form.Item>
    </>
  );

  const riskConfidenceFields = (
    <Space style={{ width: '100%' }} size={12}>
      <Form.Item label="风险等级" style={{ marginBottom: 12, flex: 1 }}>
        <Select
          value={ec.risk_level || 'medium'}
          onChange={v => onFieldChange({ risk_level: v })}
          options={[
            { value: 'low', label: label.risk('low') },
            { value: 'medium', label: label.risk('medium') },
            { value: 'high', label: label.risk('high') },
            { value: 'critical', label: label.risk('critical') },
          ]}
          style={{ width: '100%' }}
        />
      </Form.Item>
    </Space>
  );

  const acceptanceCriteriaField = (
    <Form.Item label="验收标准" style={{ marginBottom: 12 }}>
      <Input.TextArea
        value={Array.isArray(ec.acceptance_criteria) ? (ec.acceptance_criteria as unknown as string[]).join('\n') : (ec.acceptance_criteria || '')}
        onChange={e => onFieldChange({ acceptance_criteria: e.target.value ? e.target.value.split('\n').filter(Boolean) : [] })}
        rows={3}
        placeholder="每行一条验收标准"
      />
    </Form.Item>
  );

  const businessRulesField = (
    <Form.Item label="业务规则" style={{ marginBottom: 12 }}>
      <Input.TextArea
        value={Array.isArray(ec.business_rules) ? (ec.business_rules as unknown as string[]).join('\n') : (ec.business_rules || '')}
        onChange={e => onFieldChange({ business_rules: e.target.value ? e.target.value.split('\n').filter(Boolean) : [] })}
        rows={3}
        placeholder="每行一条业务规则"
      />
    </Form.Item>
  );

  switch (finalType) {
    case 'functional':
      return (
        <div>
          {commonFields}
          <Form.Item label="用户角色" style={{ marginBottom: 12 }}>
            <Input value={ec.user_role || ''} onChange={e => onFieldChange({ user_role: e.target.value })} />
          </Form.Item>
          <Form.Item label="业务场景" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.scenario || ''} onChange={e => onFieldChange({ scenario: e.target.value })} rows={2} />
          </Form.Item>
          <Form.Item label="预期行为" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.expected_behavior || ''} onChange={e => onFieldChange({ expected_behavior: e.target.value })} rows={2} />
          </Form.Item>
          {acceptanceCriteriaField}
          {riskConfidenceFields}
        </div>
      );

    case 'business_rule':
      return (
        <div>
          {commonFields}
          <Form.Item label="适用场景" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.scenario || ''} onChange={e => onFieldChange({ scenario: e.target.value })} rows={2} />
          </Form.Item>
          {businessRulesField}
          <Form.Item label="预期结果" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.expected_behavior || ''} onChange={e => onFieldChange({ expected_behavior: e.target.value })} rows={2} />
          </Form.Item>
          {acceptanceCriteriaField}
          {riskConfidenceFields}
        </div>
      );

    case 'permission':
      return (
        <div>
          {commonFields}
          <Form.Item label="用户角色" style={{ marginBottom: 12 }}>
            <Input value={ec.user_role || ''} onChange={e => onFieldChange({ user_role: e.target.value })} />
          </Form.Item>
          <Form.Item label="资源或业务场景" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.scenario || ''} onChange={e => onFieldChange({ scenario: e.target.value })} rows={2} />
          </Form.Item>
          <Form.Item label="允许的操作或预期行为" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.expected_behavior || ''} onChange={e => onFieldChange({ expected_behavior: e.target.value })} rows={2} />
          </Form.Item>
          {acceptanceCriteriaField}
          {riskConfidenceFields}
        </div>
      );

    case 'non_functional':
      return (
        <div>
          {commonFields}
          <Form.Item label="需求描述" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.scenario || ''} onChange={e => onFieldChange({ scenario: e.target.value })} rows={2} placeholder="描述非功能需求的范围和目标" />
          </Form.Item>
          <Form.Item label="预期指标或行为" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.expected_behavior || ''} onChange={e => onFieldChange({ expected_behavior: e.target.value })} rows={2} placeholder="如：响应时间 < 200ms，并发支持 1000 用户" />
          </Form.Item>
          {acceptanceCriteriaField}
          {riskConfidenceFields}
        </div>
      );

    case 'data':
    case 'integration':
    default:
      return (
        <div>
          {commonFields}
          <Form.Item label="场景说明" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.scenario || ''} onChange={e => onFieldChange({ scenario: e.target.value })} rows={2} />
          </Form.Item>
          <Form.Item label="预期行为" style={{ marginBottom: 12 }}>
            <Input.TextArea value={ec.expected_behavior || ''} onChange={e => onFieldChange({ expected_behavior: e.target.value })} rows={2} />
          </Form.Item>
          {acceptanceCriteriaField}
          {riskConfidenceFields}
        </div>
      );
  }
}

// ── Final Type Select ──

interface FinalTypeSelectProps {
  value?: string;
  onChange: (value: string) => void;
  aiSuggestedType: string;
}

export function FinalTypeSelect({ value, onChange, aiSuggestedType }: FinalTypeSelectProps) {
  const isOldClarification = aiSuggestedType === 'clarification';
  const currentValue = value || (isOldClarification ? undefined : aiSuggestedType);

  return (
    <div>
      <Form.Item label="最终需求类型" required style={{ marginBottom: 4 }}>
        <Select
          value={currentValue || undefined}
          onChange={v => onChange(v)}
          placeholder="请选择最终需求类型"
          options={VALID_FINAL_TYPES.map(t => ({ value: t, label: label.requirementType(t) }))}
          style={{ width: '100%', maxWidth: 320 }}
        />
      </Form.Item>
      {value && value !== aiSuggestedType && !isOldClarification && (
        <Text type="secondary" style={{ fontSize: 12 }}>最终需求类型已由人工审核调整。</Text>
      )}
      {isOldClarification && (
        <Alert message="旧数据中的需求类型为「待澄清项」，请选择一个有效的最终需求类型。" type="warning" showIcon style={{ marginTop: 8, marginBottom: 0 }} />
      )}
    </div>
  );
}

// Re-export for convenience
export { VALID_FINAL_TYPES };
