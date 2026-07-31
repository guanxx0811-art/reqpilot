import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { HumanReviewTaskPage } from '@/features/work-orders/pages/HumanReviewTaskPage';
import { VALID_FINAL_TYPES } from '@/features/work-orders/components/ReviewDecisionCards';
import { label } from '@/lib/labels';

describe('HumanReviewTaskPage', () => {
  const wrapper = createTestWrapper();

  it('shows no-project message when no project selected', () => {
    render(<HumanReviewTaskPage />, { wrapper });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<HumanReviewTaskPage />, { wrapper });
    expect(screen.getByText('人工审核任务')).toBeDefined();
  });
});

// ── Decision completeness (updated for final type) ──

describe('isDecisionComplete', () => {
  function isComplete(d: { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null } | undefined): boolean {
    if (!d || !d.decision) return false;
    switch (d.decision) {
      case 'confirmed':
        if (!d.registry_action) return false;
        if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
        return true;
      case 'confirmed_after_edit': {
        const ec = d.edited_content as Record<string, string> | null;
        if (!ec || !ec.title?.trim()) return false;
        const finalType = ec.requirement_type;
        if (!finalType || !(VALID_FINAL_TYPES as readonly string[]).includes(finalType)) return false;
        if (!d.registry_action) return false;
        if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
        return true;
      }
      case 'clarification_required': return !!(d.clarification_note?.trim());
      case 'rejected': return !!(d.rejection_reason?.trim());
      default: return false;
    }
  }

  it('undefined decision is not complete', () => { expect(isComplete(undefined)).toBe(false); });
  it('empty decision is not complete', () => { expect(isComplete({ decision: '', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false); });
  it('confirmed with create_new is complete', () => { expect(isComplete({ decision: 'confirmed', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(true); });
  it('confirmed without registry_action is NOT complete', () => { expect(isComplete({ decision: 'confirmed', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false); });
  it('confirmed_after_edit without edited_content is NOT complete', () => { expect(isComplete({ decision: 'confirmed_after_edit', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false); });
  it('confirmed_after_edit without final requirement_type is NOT complete', () => { expect(isComplete({ decision: 'confirmed_after_edit', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: { title: 'Test' } })).toBe(false); });
  it('confirmed_after_edit with valid final type and title is complete', () => { expect(isComplete({ decision: 'confirmed_after_edit', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: { title: 'Test', requirement_type: 'functional' } })).toBe(true); });
  it('clarification_required with note is complete', () => { expect(isComplete({ decision: 'clarification_required', registry_action: null, target_requirement_id: null, clarification_note: '需要澄清', rejection_reason: '', edited_content: null })).toBe(true); });
  it('rejected with reason is complete', () => { expect(isComplete({ decision: 'rejected', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '不需要', edited_content: null })).toBe(true); });
  it('update_existing without target is NOT complete', () => { expect(isComplete({ decision: 'confirmed', registry_action: 'update_existing', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false); });
  it('confirmed_after_edit with business_rule type is complete', () => { expect(isComplete({ decision: 'confirmed_after_edit', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: { title: 'Rule', requirement_type: 'business_rule' } })).toBe(true); });
});

// ── Valid final types ──

describe('VALID_FINAL_TYPES', () => {
  it('does not include clarification', () => {
    expect((VALID_FINAL_TYPES as readonly string[]).includes('clarification')).toBe(false);
  });

  it('does not include clarification_required', () => {
    expect((VALID_FINAL_TYPES as readonly string[]).includes('clarification_required')).toBe(false);
  });

  it('does not include custom or other', () => {
    expect((VALID_FINAL_TYPES as readonly string[]).includes('custom')).toBe(false);
    expect((VALID_FINAL_TYPES as readonly string[]).includes('other')).toBe(false);
  });

  it('includes all 6 contract-supported types', () => {
    const types = VALID_FINAL_TYPES as readonly string[];
    expect(types).toContain('functional');
    expect(types).toContain('business_rule');
    expect(types).toContain('permission');
    expect(types).toContain('non_functional');
    expect(types).toContain('data');
    expect(types).toContain('integration');
    expect(types.length).toBe(6);
  });
});

// ── Label mapping ──

describe('Chinese labels', () => {
  it('review decisions are in Chinese', () => {
    expect(label.reviewDecision('confirmed')).toBe('确认');
    expect(label.reviewDecision('confirmed_after_edit')).toBe('修改后确认');
    expect(label.reviewDecision('clarification_required')).toBe('待澄清');
    expect(label.reviewDecision('rejected')).toBe('驳回');
  });

  it('registry actions are in Chinese', () => {
    expect(label.registryAction('create_new')).toBe('新增正式需求');
    expect(label.registryAction('update_existing')).toBe('更新已有需求');
    expect(label.registryAction('no_longer_applicable')).toBe('本版本不再适用');
  });

  it('requirement types are in Chinese', () => {
    expect(label.requirementType('functional')).toBe('功能需求');
    expect(label.requirementType('business_rule')).toBe('业务规则');
    expect(label.requirementType('non_functional')).toBe('非功能需求');
    expect(label.requirementType('permission')).toBe('权限需求');
    expect(label.requirementType('integration')).toBe('集成需求');
    expect(label.requirementType('data')).toBe('数据需求');
  });

  it('clarification is not in normal type labels', () => {
    const clarificationLabel = label.requirementType('clarification');
    expect(clarificationLabel).toBe('待澄清项');
  });
});
