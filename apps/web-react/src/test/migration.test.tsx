import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { MigrationPlaceholder } from '@/pages/MigrationPlaceholder';

describe('MigrationPlaceholder', () => {
  it('shows migration message for a given page', () => {
    render(
      <MemoryRouter>
        <MigrationPlaceholder title="AI 评审记录" />
      </MemoryRouter>,
    );
    expect(screen.getByText('AI 评审记录')).toBeDefined();
    expect(screen.getByText(/正在从 Streamlit 迁移至 React/)).toBeDefined();
  });

  it('shows backend support status when provided', () => {
    render(
      <MemoryRouter>
        <MigrationPlaceholder title="需求工作单" hasBackendSupport />
      </MemoryRouter>,
    );
    expect(screen.getByText('需求工作单')).toBeDefined();
    expect(screen.getByText(/后端 API 已就绪/)).toBeDefined();
  });

  it('shows return to project center button', () => {
    render(
      <MemoryRouter>
        <MigrationPlaceholder title="评估看板" />
      </MemoryRouter>,
    );
    expect(screen.getByText('返回项目中心')).toBeDefined();
  });
});
