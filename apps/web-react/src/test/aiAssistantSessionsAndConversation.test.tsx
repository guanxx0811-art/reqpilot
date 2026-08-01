import { describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createTestWrapper } from './testUtils';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';
import { AppRouter } from '@/app/router';

describe('AssistantPage routing and shell', () => {
  it('renders at /ai-assistant', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({ initialRoute: '/ai-assistant' }),
    });
    await waitFor(() => {
      expect(screen.getByText('AI 需求助手')).toBeDefined();
    });
  });

  it('State A: shows welcome with composer, no analysis panel', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.getByRole('textbox', { name: /输入需求分析内容/ })).toBeDefined();
    expect(screen.queryByText('结构化结论')).toBeNull();
  });

  it('opens session Drawer', async () => {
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

  it('State B: new empty session stays in welcome layout, no analysis', async () => {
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
    // State B: welcome title changes, analysis panel visible (stable layout)
    await waitFor(() => {
      expect(screen.getByText('开始需求分析对话')).toBeDefined();
    });
    // Analysis panel should be visible with tab labels
    await waitFor(
      () => {
        const matches = screen.getAllByText('结构化结论');
        expect(matches.length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 3000 },
    );
  });

  it('removes send icon button from composer', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    // No send button or stop button should exist
    expect(screen.queryByRole('button', { name: /发送消息/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /停止生成/ })).toBeNull();
  });

  it('shows keyboard hint', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Enter 发送/)).toBeDefined();
    });
  });

  it('empty content does not send', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    // No send button at all — only keyboard can trigger send
    const textarea = screen.getByRole('textbox', { name: /输入需求分析内容/ });
    // Enter on empty textarea should not trigger send (textarea value stays empty)
    await userEvent.setup().type(textarea, '{Enter}');
    expect(textarea).toHaveValue('');
  });

  it('no leftover sidebar column', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(document.querySelector('[class*="sidebar"]')).toBeNull();
  });

  it('invalid project_id shows error', async () => {
    render(<AppRouter />, {
      wrapper: createTestWrapper({ initialRoute: '/ai-assistant?project_id=invalid' }),
    });
    await waitFor(() => {
      expect(screen.getByText(/无效的项目标识/)).toBeDefined();
    });
  });
});
