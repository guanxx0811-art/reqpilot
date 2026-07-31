import { describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createTestWrapper } from './testUtils';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';

async function createAndSelectSession() {
  const user = userEvent.setup();
  render(<AssistantPage />, { wrapper: createTestWrapper() });
  await waitFor(() => {
    expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
  });
  await user.click(screen.getByRole('button', { name: /新建会话/ }));
  await waitFor(() => {
    expect(screen.getByText(/开始需求分析对话/)).toBeDefined();
  });
  return user;
}

describe('Conclusions and Context (Task 4)', () => {
  it('renders assistant page with analysis tabs', async () => {
    await createAndSelectSession();
    // After creating session, the default tab shows empty conclusions
    await waitFor(() => {
      expect(screen.getByText(/AI 尚未生成结构化结论/)).toBeDefined();
    });
  });

  it('export and work order buttons are not rendered', async () => {
    await createAndSelectSession();
    // These future features must not appear in the DOM
    await waitFor(() => {
      expect(screen.getByText(/AI 尚未生成结构化结论/)).toBeDefined();
    });
    expect(screen.queryByRole('button', { name: /导出/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /创建工作单/ })).toBeNull();
  });

  it('shows empty conclusion message for new session', async () => {
    await createAndSelectSession();
    // Default tab is conclusions - should show empty state
    await waitFor(() => {
      expect(screen.getByText(/AI 尚未生成结构化结论/)).toBeDefined();
    });
  });
});

describe('Accessibility (Task 5)', () => {
  it('composer has aria-label', async () => {
    await createAndSelectSession();
    await waitFor(() => {
      expect(
        screen.getByPlaceholderText(/输入需求分析内容/),
      ).toBeDefined();
    });
    const textarea = screen.getByPlaceholderText(/输入需求分析内容/);
    expect(textarea.getAttribute('aria-label')).toBe('输入需求分析内容');
  });

  it('send button has aria-label', async () => {
    await createAndSelectSession();
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /发送消息/ })).toBeDefined();
    });
  });

  it('New Session button has aria-label', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
  });

  it('input clears after send using Enter', async () => {
    const user = await createAndSelectSession();
    await waitFor(() => {
      expect(
        screen.getByPlaceholderText(/输入需求分析内容/),
      ).toBeDefined();
    });
    const textarea = screen.getByPlaceholderText(/输入需求分析内容/);
    await user.type(textarea, '分析退款流程');
    await user.type(textarea, '{Enter}');
    await waitFor(() => {
      expect(textarea).toHaveValue('');
    });
  });
});
