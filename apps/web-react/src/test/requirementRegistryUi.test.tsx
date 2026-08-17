import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import type { ReactNode } from 'react';

// ── Mocks ──

const { mockUseRequirements, PROJECT_UUID, REQUIREMENT_UUID } = vi.hoisted(() => ({
  mockUseRequirements: vi.fn(),
  PROJECT_UUID: 'be6fe47d-6857-4c3e-85be-279c385735f0',
  REQUIREMENT_UUID: 'a1b2c3d4-e5f6-4789-8abc-def012345678',
}));

vi.mock('@/features/requirements/hooks', () => ({
  useRequirements: (...args: unknown[]) => mockUseRequirements(...args),
}));

vi.mock('@/features/projects/context', () => ({
  useProjectContext: () => ({
    currentProject: { id: PROJECT_UUID, name: '测试项目' },
    selectProject: vi.fn(),
    clearProject: vi.fn(),
  }),
}));

import { RequirementRegistryPage } from '@/features/requirements/pages/RequirementRegistryPage';

// ── Helpers ──

function makeWrapper(qc: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={qc}>
        <MemoryRouter>{children}</MemoryRouter>
      </QueryClientProvider>
    );
  };
}

function makeReq() {
  return {
    id: REQUIREMENT_UUID,
    project_id: PROJECT_UUID,
    origin_key: 'REQ-SRC-1',
    status: 'confirmed',
    requirement_type: 'functional',
    title: '核心需求：系统应支持仓储入库',
    risk_level: 'medium',
    current_version: 1,
    created_at: '2026-08-17T00:00:00Z',
  };
}

function mockLoaded() {
  mockUseRequirements.mockReturnValue({
    data: [makeReq()],
    isLoading: false,
    isError: false,
    error: null,
    refetch: vi.fn(),
  });
}

// ── Tests ──

describe('RequirementRegistryPage — 隐藏内部 UUID', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    mockUseRequirements.mockReset();
  });

  it('不显示 Requirement ID 列', () => {
    mockLoaded();
    render(<RequirementRegistryPage />, { wrapper: makeWrapper(qc) });
    expect(screen.queryByText('Requirement ID')).toBeNull();
  });

  it('可见内容不包含 raw UUID', () => {
    mockLoaded();
    const { container } = render(<RequirementRegistryPage />, { wrapper: makeWrapper(qc) });
    expect(container.textContent).not.toContain(REQUIREMENT_UUID);
    expect(container.textContent).not.toContain(PROJECT_UUID);
  });

  it('显示人类可读标题列', () => {
    mockLoaded();
    render(<RequirementRegistryPage />, { wrapper: makeWrapper(qc) });
    expect(screen.getByText('核心需求：系统应支持仓储入库')).toBeDefined();
    expect(screen.getAllByText('标题').length).toBeGreaterThan(0);
  });
});
