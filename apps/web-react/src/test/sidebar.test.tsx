import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { SidebarNavigation } from '@/layouts/SidebarNavigation';

describe('SidebarNavigation', () => {
  const wrapper = createTestWrapper();

  it('renders brand name', () => {
    render(<SidebarNavigation />, { wrapper });
    expect(screen.getByText('ReqPilot')).toBeDefined();
  });

  it('renders menu groups', () => {
    render(<SidebarNavigation />, { wrapper });
    expect(screen.getByText('工作台')).toBeDefined();
    expect(screen.getByText('需求处理')).toBeDefined();
    expect(screen.getByText('质量评估')).toBeDefined();
  });

  it('project center is enabled (no migration label)', () => {
    render(<SidebarNavigation />, { wrapper });
    const item = screen.getByText('项目中心');
    expect(item).toBeDefined();
  });

  it('marks non-migrated items with migration label', () => {
    render(<SidebarNavigation />, { wrapper });
    expect(screen.getByText(/需求工作单（迁移中）/)).toBeDefined();
  });
});
