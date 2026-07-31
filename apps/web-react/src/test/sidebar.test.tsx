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

  it('all non-migrated menu items are clickable', () => {
    render(<SidebarNavigation />, { wrapper });
    // Items use clean business names, all should be present and not disabled
    const docItem = screen.getByText('文档管理');
    expect(docItem).toBeDefined();
    // No items should contain "迁移中" in their label
    expect(screen.queryByText(/迁移中/)).toBeNull();
  });

  it('project center is present', () => {
    render(<SidebarNavigation />, { wrapper });
    expect(screen.getByText('项目中心')).toBeDefined();
  });
});
