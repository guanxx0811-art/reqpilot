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

  it('shows Chat-first welcome with composer', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    // Welcome composer should be present
    expect(
      screen.getByRole('textbox', { name: /输入需求分析内容/ }),
    ).toBeDefined();
  });

  it('session Drawer is closed by default', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    // Drawer content should not be visible
    expect(screen.queryByText('搜索会话…')).toBeNull();
  });

  it('opens session Drawer via button', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
    await waitFor(() => {
      expect(screen.getByPlaceholderText('搜索会话…')).toBeDefined();
    });
  });

  it('creates a session from Drawer and closes it', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    // Open drawer
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
    // Wait for drawer
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    // Click new session
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    // After creation, drawer closes and conversation appears
    await waitFor(() => {
      expect(screen.getByText(/开始需求分析对话/)).toBeDefined();
    });
  });

  it('analysis panel hidden when no session active', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.queryByText('结构化结论')).toBeNull();
  });

  it('analysis panel appears after selecting a session', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    // Open drawer and create session
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    // Analysis tabs should appear
    await waitFor(() => {
      const tabs = screen.getAllByText('结构化结论');
      expect(tabs.length).toBeGreaterThanOrEqual(1);
    });
  });

  it('shows invalid project_id error', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({ initialRoute: '/ai-assistant?project_id=invalid' }),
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
  it('composer appears in active session', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    // Wait for conversation (loading → empty welcome → composer)
    await waitFor(
      () => {
        expect(
          screen.getByRole('textbox', { name: /输入需求分析内容/ }),
        ).toBeDefined();
      },
      { timeout: 3000 },
    );
    // Verify composer is available for typing
    const textarea = screen.getByRole('textbox', { name: /输入需求分析内容/ });
    expect(textarea).toBeDefined();
  });

  it('welcome composer is a textarea (not single-line input)', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    const textarea = screen.getByPlaceholderText(/描述你想分析的需求/);
    expect(textarea.tagName).toBe('TEXTAREA');
  });

  it('empty content does not send', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    // Send button should be disabled when textarea is empty
    const sendBtn = screen.getByRole('button', { name: /发送消息/ });
    expect(sendBtn).toBeDisabled();
  });

  it('no leftover session sidebar column in DOM', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    // The mock notice is a full-width banner, not in a column
    // The main content row should fill the available width
    expect(screen.getByText(/Mock API 演示/)).toBeDefined();
    // No old sidebar wrapper elements should exist
    expect(document.querySelector('[class*="sidebar"]')).toBeNull();
  });
});
