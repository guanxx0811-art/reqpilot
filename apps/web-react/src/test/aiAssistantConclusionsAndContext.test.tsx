import { describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createTestWrapper } from './testUtils';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';

describe('Conclusions and Context', () => {
  it('no analysis panel without session', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.queryByText('结构化结论')).toBeNull();
  });

  it('analysis panel visible with empty session (stable layout)', async () => {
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
    await waitFor(() => {
      expect(screen.getByText('开始需求分析对话')).toBeDefined();
    });
    // With active session in chat mode, analysis panel should be visible (empty state inside)
    await waitFor(
      () => {
        const matches = screen.getAllByText('结构化结论');
        expect(matches.length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 3000 },
    );
  });

  it('analysis panel appears after first message', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    // Open drawer, create session
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    // State B: empty session welcome
    await waitFor(() => {
      expect(screen.getByText('开始需求分析对话')).toBeDefined();
    });
    // Send first message
    const textarea = screen.getByRole('textbox', { name: /输入需求分析内容/ });
    await user.type(textarea, '分析退款流程');
    await user.type(textarea, '{Enter}');
    // State C: ConversationPanel + analysis panel should appear
    await waitFor(
      () => {
        const tabs = screen.getAllByText('结构化结论');
        expect(tabs.length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 3000 },
    );
  });

  it('no User Story, Export, or WorkOrder UI', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.queryByRole('button', { name: /导出/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /创建工作单/ })).toBeNull();
  });
});

describe('Accessibility', () => {
  it('composer has aria-label', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    const textarea = screen.getByRole('textbox', { name: /输入需求分析内容/ });
    expect(textarea).toBeDefined();
  });

  it('drawer button has aria-label', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
  });

  it('new session button has aria-label', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /打开会话列表/ })).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /打开会话列表/ }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
    });
  });
});
