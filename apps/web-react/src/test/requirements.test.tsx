import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { RequirementRegistryPage } from '@/features/requirements/pages/RequirementRegistryPage';

describe('RequirementRegistryPage', () => {
  const wrapper = createTestWrapper();

  it('shows no-project message when no project is selected', () => {
    render(<RequirementRegistryPage />, { wrapper });
    expect(screen.getByText('尚未选择项目')).toBeDefined();
  });

  it('shows page header', () => {
    render(<RequirementRegistryPage />, { wrapper });
    expect(screen.getByText('需求登记表')).toBeDefined();
  });
});
