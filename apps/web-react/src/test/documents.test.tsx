import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { DocumentManagerPage } from '@/features/documents/pages/DocumentManagerPage';

describe('DocumentManagerPage', () => {
  it('shows no-project message when no project is selected', () => {
    render(<DocumentManagerPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<DocumentManagerPage />, { wrapper: createTestWrapper() });
    expect(screen.getByText('文档管理')).toBeDefined();
  });
});
