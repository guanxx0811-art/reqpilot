import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { WorkOrderListPage } from '@/features/work-orders/pages/WorkOrderListPage';

describe('WorkOrderListPage', () => {
  it('shows no-project message when no project is selected', () => {
    render(<WorkOrderListPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<WorkOrderListPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('需求工作单')).toBeDefined();
  });
});
