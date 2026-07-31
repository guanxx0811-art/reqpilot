import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { AIReviewPage } from '@/features/reviews/pages/AIReviewPage';

describe('AIReviewPage', () => {
  it('shows no-project message when no project is selected', () => {
    render(<AIReviewPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<AIReviewPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('AI 评审记录')).toBeDefined();
  });
});
