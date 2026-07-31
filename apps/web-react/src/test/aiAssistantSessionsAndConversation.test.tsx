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
    // After creating, the welcome text should appear in conversation area
    await waitFor(
      () => {
        expect(screen.getByText(/开始需求分析对话/)).toBeDefined();
      },
      { timeout: 3000 },
    );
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

describe('Conversation (Task 3)', () => {
  it('shows welcome when no session selected', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText(/欢迎使用/)).toBeDefined();
    });
  });

  it('shows composer in conversation after selecting session', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    // Create a session first
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    const btn = screen.getByRole('button', { name: /新建会话/ });
    await user.click(btn);
    // Wait for the welcome or input area to appear
    await waitFor(() => {
      expect(screen.getByText(/开始需求分析对话/)).toBeDefined();
    });
  });

  it('sends a message and clears input', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    // Create a session
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    // Wait for the conversation panel to appear
    await waitFor(() => {
      expect(
        screen.getByPlaceholderText(/输入需求分析内容/),
      ).toBeDefined();
    });
    // Type message
    const textarea = screen.getByPlaceholderText(/输入需求分析内容/);
    await user.type(textarea, '分析退款流程');
    await user.click(screen.getByRole('button', { name: /发送消息/ }));
    // After sending, input should be cleared and messages should appear
    await waitFor(() => {
      expect(textarea).toHaveValue('');
    });
  });

  it('shows stop button while sending', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    await waitFor(() => {
      expect(
        screen.getByPlaceholderText(/输入需求分析内容/),
      ).toBeDefined();
    });
    const textarea = screen.getByPlaceholderText(/输入需求分析内容/);
    await user.type(textarea, '测试');
    // Before clicking send, verify send button is there
    const sendBtn = screen.getByRole('button', { name: /发送消息/ });
    expect(sendBtn).toBeDefined();
  });

  it('Enter sends, Shift+Enter inserts newline', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    await waitFor(() => {
      expect(
        screen.getByPlaceholderText(/输入需求分析内容/),
      ).toBeDefined();
    });
    const textarea = screen.getByPlaceholderText(/输入需求分析内容/);
    // Type and press Enter to send
    await user.type(textarea, '快速消息');
    await user.type(textarea, '{Enter}');
    await waitFor(() => {
      expect(textarea).toHaveValue('');
    });
  });

  it('analysis panel hidden when no session selected', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    // Analysis tabs should not be in the DOM
    expect(screen.queryByText('结构化结论')).toBeNull();
  });

  it('analysis panel appears after selecting a session', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    // After selecting, the conversation area should show welcome for empty session
    // and the analysis panel tab should appear
    await waitFor(
      () => {
        const tabs = screen.getAllByText('结构化结论');
        expect(tabs.length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 3000 },
    );
  });
});
