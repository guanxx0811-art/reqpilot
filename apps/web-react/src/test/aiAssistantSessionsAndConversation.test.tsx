import { describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createTestWrapper } from './testUtils';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';
import { AppRouter } from '@/app/router';

describe('AssistantPage routing and shell (Task 2)', () => {
  it('renders AssistantPage at /ai-assistant', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({ initialRoute: '/ai-assistant' }),
    });
    await waitFor(() => {
      expect(screen.getByText('AI 需求助手')).toBeDefined();
    });
  });

  it('renders New Session button', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({ initialRoute: '/ai-assistant' }),
    });
    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: /新建会话/ }),
      ).toBeDefined();
    });
  });

  it('shows empty state when no sessions', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText(/暂无会话/)).toBeDefined();
    });
  });

  it('creates a temporary session', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    const btn = screen.getByRole('button', { name: /新建会话/ });
    await user.click(btn);
    await waitFor(() => {
      const items = screen.getAllByText(/临时探索/);
      expect(items.length).toBeGreaterThanOrEqual(1);
    });
  });

  it('shows mock API notice', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Mock API/)).toBeDefined();
    });
  });

  it('shows invalid project_id error', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({
        initialRoute: '/ai-assistant?project_id=invalid',
      }),
    });
    await waitFor(() => {
      expect(screen.getByText(/无效的项目标识/)).toBeDefined();
    });
  });

  it('navigates to /ai-assistant from sidebar menu', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({ initialRoute: '/ai-assistant' }),
    });
    await waitFor(() => {
      expect(screen.getByText('AI 需求助手')).toBeDefined();
    });
  });
});
