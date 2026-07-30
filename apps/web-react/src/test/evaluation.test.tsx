import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { EvaluationDashboardPage } from '@/features/evaluation/pages/EvaluationDashboardPage';

describe('EvaluationDashboardPage', () => {
  it('shows page header', () => {
    render(<EvaluationDashboardPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('评估看板')).toBeDefined();
  });
});
