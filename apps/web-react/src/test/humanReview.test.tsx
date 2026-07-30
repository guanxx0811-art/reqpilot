import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { HumanReviewTaskPage } from '@/features/work-orders/pages/HumanReviewTaskPage';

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

describe('Decision validation', () => {
  // Replicate isDecisionComplete logic for testing
  function isComplete(d: { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null } | undefined): boolean {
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
      case 'clarification_required': return !!(d.clarification_note?.trim());
      case 'rejected': return !!(d.rejection_reason?.trim());
      default: return false;
    }
  }

  it('undefined decision is not complete', () => {
    expect(isComplete(undefined)).toBe(false);
  });

  it('empty decision string is not complete', () => {
    expect(isComplete({ decision: '', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false);
  });

  it('confirmed with create_new is complete', () => {
    expect(isComplete({ decision: 'confirmed', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(true);
  });

  it('confirmed without registry_action is NOT complete', () => {
    expect(isComplete({ decision: 'confirmed', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false);
  });

  it('confirmed_after_edit without edited_content is NOT complete', () => {
    expect(isComplete({ decision: 'confirmed_after_edit', registry_action: 'create_new', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false);
  });

  it('clarification_required without note is NOT complete', () => {
    expect(isComplete({ decision: 'clarification_required', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false);
  });

  it('clarification_required with note is complete', () => {
    expect(isComplete({ decision: 'clarification_required', registry_action: null, target_requirement_id: null, clarification_note: '需要澄清', rejection_reason: '', edited_content: null })).toBe(true);
  });

  it('rejected without reason is NOT complete', () => {
    expect(isComplete({ decision: 'rejected', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false);
  });

  it('rejected with reason is complete', () => {
    expect(isComplete({ decision: 'rejected', registry_action: null, target_requirement_id: null, clarification_note: '', rejection_reason: '不需要', edited_content: null })).toBe(true);
  });

  it('update_existing without target_requirement_id is NOT complete', () => {
    expect(isComplete({ decision: 'confirmed', registry_action: 'update_existing', target_requirement_id: null, clarification_note: '', rejection_reason: '', edited_content: null })).toBe(false);
  });
});
