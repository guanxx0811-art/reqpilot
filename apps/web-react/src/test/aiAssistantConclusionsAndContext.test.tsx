import { describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createTestWrapper } from './testUtils';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';

async function createAndSelectSession() {
  const user = userEvent.setup();
  render(<AssistantPage />, { wrapper: createTestWrapper() });
  // Open drawer
  await waitFor(() => {
    expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
  });
  await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
  // Click new session
  await waitFor(() => {
    expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
  });
  await user.click(screen.getByRole('button', { name: /新建会话/ }));
  // Wait for conversation panel
  await waitFor(
    () => {
      expect(screen.getByText(/开始需求分析对话/)).toBeDefined();
    },
    { timeout: 3000 },
  );
  return user;
}

describe('Conclusions and Context (Task 4)', () => {
  it('renders assistant page with analysis tabs', async () => {
    await createAndSelectSession();
    // Analysis panel tabs should appear
    await waitFor(() => {
      const tabs = screen.getAllByText('结构化结论');
      expect(tabs.length).toBeGreaterThanOrEqual(1);
    });
  });

  it('export and work order buttons are not rendered', async () => {
    await createAndSelectSession();
    await waitFor(() => {
      expect(screen.getByText(/AI 尚未生成结构化结论/)).toBeDefined();
    });
    expect(screen.queryByRole('button', { name: /导出/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /创建工作单/ })).toBeNull();
  });

  it('analysis panel not present without session', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.queryByText('结构化结论')).toBeNull();
  });
});

describe('Accessibility (Task 5)', () => {
  it('composer has aria-label', async () => {
    await createAndSelectSession();
    await waitFor(() => {
      expect(
        screen.getByRole('textbox', { name: /输入需求分析内容/ }),
      ).toBeDefined();
    });
    const textarea = screen.getByRole('textbox', { name: /输入需求分析内容/ });
    expect(textarea.getAttribute('aria-label')).toBe('输入需求分析内容');
  });

  it('welcome composer has aria-label', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    const textarea = screen.getByRole('textbox', { name: /输入需求分析内容/ });
    expect(textarea.getAttribute('aria-label')).toBe('输入需求分析内容');
  });

  it('New Session button has aria-label', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    // Open drawer
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await userEvent.setup().click(screen.getByRole('button', { name: /打开会话列表/ }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
  });

  it('drawer button has aria-label', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
  });
});
