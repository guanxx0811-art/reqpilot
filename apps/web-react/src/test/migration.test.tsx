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
    expect(
      screen.getByText(/正在从 Streamlit 迁移至 React/),
    ).toBeDefined();
  });
});
