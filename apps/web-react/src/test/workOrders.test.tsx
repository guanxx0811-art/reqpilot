import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { WorkOrderListPage } from '@/features/work-orders/pages/WorkOrderListPage';
import { label } from '@/lib/labels';

describe('WorkOrderListPage', () => {
  const wrapper = createTestWrapper();

  it('shows no-project message', () => {
    render(<WorkOrderListPage />, { wrapper });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<WorkOrderListPage />, { wrapper });
    expect(screen.getByText('需求工作单')).toBeDefined();
  });
});

describe('Chinese labels', () => {
  it('does not expose raw enum in workOrderStatus', () => {
    expect(label.workOrderStatus('draft')).toBe('草稿');
    expect(label.workOrderStatus('completed')).toBe('已完成');
    expect(label.workOrderStatus('awaiting_human_review')).toBe('待人工审核');
    expect(label.workOrderStatus('registration_failed')).toBe('需求登记失败');
  });

  it('does not expose raw enum in workOrderPhase', () => {
    expect(label.workOrderPhase('document_preparation')).toBe('文档准备');
    expect(label.workOrderPhase('ai_review')).toBe('AI 需求评审');
    expect(label.workOrderPhase('human_review')).toBe('人工审核');
    expect(label.workOrderPhase('requirement_registration')).toBe('记入需求登记表');
  });

  it('does not expose raw enum in reviewDecision', () => {
    expect(label.reviewDecision('confirmed')).toBe('确认');
    expect(label.reviewDecision('confirmed_after_edit')).toBe('修改后确认');
    expect(label.reviewDecision('clarification_required')).toBe('待澄清');
    expect(label.reviewDecision('rejected')).toBe('驳回');
  });

  it('does not expose raw enum in registryAction', () => {
    expect(label.registryAction('create_new')).toBe('新增正式需求');
    expect(label.registryAction('update_existing')).toBe('更新已有需求');
    expect(label.registryAction('no_longer_applicable')).toBe('本版本不再适用');
  });

  it('provides safe fallback for unknown values', () => {
    expect(label.workOrderStatus('unknown_status')).toContain('未知状态');
    expect(label.requirementType('unknown_type')).toContain('未知类型');
  });
});
