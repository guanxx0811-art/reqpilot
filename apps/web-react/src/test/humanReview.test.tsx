import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { HumanReviewTaskPage } from '@/features/work-orders/pages/HumanReviewTaskPage';

describe('HumanReviewTaskPage', () => {
  const wrapper = createTestWrapper();

  it('shows no-project message when no project is selected', () => {
    render(<HumanReviewTaskPage />, { wrapper });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<HumanReviewTaskPage />, { wrapper });
    expect(screen.getByText('人工审核任务')).toBeDefined();
  });
});
