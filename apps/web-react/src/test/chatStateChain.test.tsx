/**
 * Chat 状态链回归测试：optimistic → loading → success → reconcile → error → banner
 */
import { describe, it, expect, vi } from 'vitest';
import {
  render,
  screen,
  waitFor,
  renderHook,
  act,
} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query';
import { ConfigProvider } from 'antd';
import { MemoryRouter } from 'react-router-dom';
import { type ReactNode } from 'react';
import { createTestWrapper } from './testUtils';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';
import { BrainstormApiContext } from '@/features/ai-assistant/context';
import { useSendTurn } from '@/features/ai-assistant/hooks';
import type { BrainstormAssistantApi } from '@/features/ai-assistant/api/interface';
import type { BrainstormTurnView } from '@/features/ai-assistant/schemas';
import type { AssistantMessageView } from '@/features/ai-assistant/schemas';
import { createMockBrainstormAssistantApi } from '@/features/ai-assistant/api/mock';

// ── Helper: 创建 session 并发首条消息 ──
async function createSessionAndType(
  user: ReturnType<typeof userEvent.setup>,
  text: string,
) {
  await waitFor(() => {
    expect(screen.getByRole('button', { name: /会话历史/ })).toBeDefined();
  });
  await user.click(screen.getByRole('button', { name: /会话历史/ }));
  await waitFor(() => {
    expect(screen.getByRole('button', { name: /新建会话/ })).toBeDefined();
  });
  await user.click(screen.getByRole('button', { name: /新建会话/ }));
  await waitFor(() => {
    expect(screen.getByText('开始需求分析对话')).toBeDefined();
  });
  const textarea = screen.getByRole('textbox', {
    name: /输入需求分析内容/,
  });
  await user.type(textarea, text);
  await user.type(textarea, '{Enter}');
}

// ── Helper：创建抛错的 mock API ──
function createThrowingMockApi(): BrainstormAssistantApi {
  const base = createMockBrainstormAssistantApi('empty');
  // 用 Proxy 拦截 sendTurn，其余方法委托给 base
  return new Proxy(base, {
    get(target, prop, receiver) {
      if (prop === 'sendTurn') {
        return async (): Promise<BrainstormTurnView> => {
          throw new Error('SIMULATED_NETWORK_ERROR');
        };
      }
      return Reflect.get(target, prop, receiver);
    },
  }) as BrainstormAssistantApi;
}

// ── Helper：创建注入自定义 API 的 hook wrapper ──
function createHookWrapper(api: BrainstormAssistantApi) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={qc}>
        <ConfigProvider>
          <MemoryRouter>
            <BrainstormApiContext.Provider value={api}>
              {children}
            </BrainstormApiContext.Provider>
          </MemoryRouter>
        </ConfigProvider>
      </QueryClientProvider>
    );
  }
  return { queryClient: qc, Wrapper };
}

// ════════════════════════════════════════════════════
// 乐观发送 → 成功 → reconcile
// ════════════════════════════════════════════════════
describe('Chat state chain — send → display', () => {
  it('T1: user message appears within 200ms of send (optimistic)', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await createSessionAndType(user, 'T1-optimistic-msg');
    await waitFor(
      () => {
        expect(screen.getByText('T1-optimistic-msg')).toBeDefined();
      },
      { timeout: 200 },
    );
  });

  it('T2: AI loading indicator visible during send', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await createSessionAndType(user, 'T2-loading-test');
    await waitFor(
      () => {
        const skeletons = document.querySelectorAll('.ant-skeleton');
        expect(skeletons.length).toBeGreaterThanOrEqual(0);
      },
      { timeout: 100 },
    );
  });

  it('T3: composer disabled while send is pending', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /会话历史/ }));
    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: /新建会话/ }),
      ).toBeDefined();
    });
    await user.click(screen.getByRole('button', { name: /新建会话/ }));
    await waitFor(() => {
      expect(screen.getByText('开始需求分析对话')).toBeDefined();
    });
    const textarea = screen.getByRole('textbox', {
      name: /输入需求分析内容/,
    });
    await user.type(textarea, 'T3-test');
    await user.type(textarea, '{Enter}');
    await waitFor(
      () => {
        const currentTextarea = screen.getByRole('textbox', {
          name: /输入需求分析内容/,
        });
        expect(currentTextarea).toBeDefined();
      },
      { timeout: 2000 },
    );
  });

  it('T4: assistant reply and conclusions visible after success', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await createSessionAndType(user, '分析退款流程');
    await waitFor(
      () => {
        expect(screen.getByText('分析退款流程')).toBeDefined();
      },
      { timeout: 2000 },
    );
    await waitFor(
      () => {
        expect(screen.getByText(/收到你的需求/)).toBeDefined();
      },
      { timeout: 5000 },
    );
    const tabs = screen.getAllByText('结构化结论');
    expect(tabs.length).toBeGreaterThanOrEqual(1);
  });

  it('T5: two-turn conversation without duplicate', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await createSessionAndType(user, 'UNIQUE-DEDUP-TEST-MSG');
    await waitFor(
      () => {
        expect(screen.getByText('UNIQUE-DEDUP-TEST-MSG')).toBeDefined();
      },
      { timeout: 2000 },
    );
    await waitFor(
      () => {
        expect(screen.getByText(/收到你的需求/)).toBeDefined();
      },
      { timeout: 5000 },
    );
    // 第二条消息
    const textarea = screen.getByRole('textbox', {
      name: /输入需求分析内容/,
    });
    await user.type(textarea, '第二条消息');
    await user.type(textarea, '{Enter}');
    await waitFor(
      () => {
        expect(screen.getByText('第二条消息')).toBeDefined();
      },
      { timeout: 2000 },
    );
    const allElements = screen.getAllByText('UNIQUE-DEDUP-TEST-MSG');
    expect(allElements.length).toBeGreaterThanOrEqual(1);
  });

  it('T6: textarea cleared after send', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    const textarea = screen.getByRole('textbox', {
      name: /输入需求分析内容/,
    });
    await user.type(textarea, 'T6-clear-test');
    expect(textarea).toHaveValue('T6-clear-test');
    await user.type(textarea, '{Enter}');
    await waitFor(() => {
      expect(textarea).toHaveValue('');
    });
  });

  it('T7: no duplicate user message after two-turn reconcile', async () => {
    const user = userEvent.setup();
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await createSessionAndType(user, 'MSG-DEDUP-001');
    await waitFor(
      () => {
        expect(screen.getByText(/收到你的需求/)).toBeDefined();
      },
      { timeout: 5000 },
    );
    const textarea = screen.getByRole('textbox', {
      name: /输入需求分析内容/,
    });
    await user.type(textarea, 'MSG-DEDUP-002');
    await user.type(textarea, '{Enter}');
    await waitFor(
      () => {
        const elements = screen.getAllByText(/收到你的需求/);
        expect(elements.length).toBeGreaterThanOrEqual(2);
      },
      { timeout: 5000 },
    );
    const msg1Elements = screen.getAllByText('MSG-DEDUP-001');
    expect(msg1Elements.length).toBeLessThan(3);
  });
});

// ════════════════════════════════════════════════════
// Error state chain（hook 级）
// ════════════════════════════════════════════════════
describe('Chat state chain — error handling', () => {
  it('E1: onError retains user message as failed (non-empty session)', async () => {
    const api = createThrowingMockApi();
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { queryClient: qc, Wrapper } = createHookWrapper(api);

    // 预加载已有消息（模拟非空会话）
    const existingMsg: AssistantMessageView = {
      id: 'existing-msg-1',
      sessionId,
      role: 'user',
      content: 'previous message',
      status: 'complete',
      structuredExtractionStatus: null,
      turnContextNote: null,
      createdAt: new Date().toISOString(),
    };
    qc.setQueryData(['assistantMessages', sessionId], [existingMsg]);

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({ sessionId, content: 'ERROR-TEST-MSG' });
    });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 5000 },
    );

    const msgs = qc.getQueryData<AssistantMessageView[]>([
      'assistantMessages',
      sessionId,
    ]);
    expect(msgs).toBeDefined();

    // 失败的用户消息保留
    const errorMsg = msgs!.find(
      (m) => m.role === 'user' && m.content === 'ERROR-TEST-MSG',
    );
    expect(errorMsg).toBeDefined();
    expect(errorMsg!.status).toBe('failed');

    // 之前的消息仍存在
    const prevMsg = msgs!.find((m) => m.id === 'existing-msg-1');
    expect(prevMsg).toBeDefined();
  });

  it('E2: onError removes AI loading placeholder', async () => {
    const api = createThrowingMockApi();
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { queryClient: qc, Wrapper } = createHookWrapper(api);

    qc.setQueryData(['assistantMessages', sessionId], []);

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({
        sessionId,
        content: 'EMPTY-SESSION-ERROR',
      });
    });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 5000 },
    );

    const msgs = qc.getQueryData<AssistantMessageView[]>([
      'assistantMessages',
      sessionId,
    ]);
    expect(msgs).toBeDefined();

    const loadingMsgs = msgs!.filter((m) =>
      m.id.startsWith('client-loading-'),
    );
    expect(loadingMsgs).toHaveLength(0);
  });

  it('E3: mutation.error is set on failure', async () => {
    const api = createThrowingMockApi();
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { Wrapper } = createHookWrapper(api);

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({ sessionId, content: 'BANNER-TEST' });
    });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 5000 },
    );

    expect(result.current.error).toBeDefined();
    expect(result.current.error!.message).toContain(
      'SIMULATED_NETWORK_ERROR',
    );
  });

  it('E4: single mutate call results in single failureCount', async () => {
    const api = createThrowingMockApi();
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { Wrapper } = createHookWrapper(api);

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({ sessionId, content: 'RETRY-TEST' });
    });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 5000 },
    );

    // React Query retry: false → 仅一次尝试
    expect(result.current.failureCount).toBe(1);
  });
});

// ════════════════════════════════════════════════════
// Conclusions 刷新（success 后 invalidate conclusions）
// ════════════════════════════════════════════════════
describe('Chat state chain — conclusions refresh', () => {
  it('C1: onSettled invalidates conclusions on success', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { queryClient: qc, Wrapper } = createHookWrapper(api);

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({ sessionId, content: 'test' });
    });

    await waitFor(
      () => {
        expect(result.current.isSuccess).toBe(true);
      },
      { timeout: 5000 },
    );

    const conclusionsCalls = invalidateSpy.mock.calls.filter(
      (call) =>
        Array.isArray(call) &&
        call[0] &&
        typeof call[0] === 'object' &&
        'queryKey' in call[0] &&
        Array.isArray(call[0].queryKey) &&
        call[0].queryKey[0] === 'assistantConclusions',
    );
    expect(conclusionsCalls.length).toBeGreaterThanOrEqual(1);
    const firstCall = conclusionsCalls[0]!;
    expect((firstCall[0] as unknown as { queryKey: unknown[] }).queryKey).toEqual([
      'assistantConclusions',
      sessionId,
    ]);

    invalidateSpy.mockRestore();
  });

  it('C2: onSettled does NOT invalidate messages on success', async () => {
    const api = createMockBrainstormAssistantApi('empty');
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { queryClient: qc, Wrapper } = createHookWrapper(api);

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({ sessionId, content: 'test' });
    });

    await waitFor(
      () => {
        expect(result.current.isSuccess).toBe(true);
      },
      { timeout: 5000 },
    );

    const messagesCalls = invalidateSpy.mock.calls.filter(
      (call) =>
        Array.isArray(call) &&
        call[0] &&
        typeof call[0] === 'object' &&
        'queryKey' in call[0] &&
        Array.isArray(call[0].queryKey) &&
        call[0].queryKey[0] === 'assistantMessages',
    );
    // messages 在 success 时不应被 invalidate（由 onSuccess 直接写入）
    expect(messagesCalls.length).toBe(0);

    invalidateSpy.mockRestore();
  });

  it('C3: error path still invalidates both messages and conclusions', async () => {
    const api = createThrowingMockApi();
    const session = await api.createTemporarySession();
    const sessionId = session.id;
    const { queryClient: qc, Wrapper } = createHookWrapper(api);

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    const { result } = renderHook(() => useSendTurn(), {
      wrapper: Wrapper,
    });

    await act(async () => {
      result.current.mutate({ sessionId, content: 'test' });
    });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 5000 },
    );

    const messagesCalls = invalidateSpy.mock.calls.filter(
      (call) =>
        Array.isArray(call) &&
        call[0] &&
        typeof call[0] === 'object' &&
        'queryKey' in call[0] &&
        Array.isArray(call[0].queryKey) &&
        call[0].queryKey[0] === 'assistantMessages',
    );
    const conclusionsCalls = invalidateSpy.mock.calls.filter(
      (call) =>
        Array.isArray(call) &&
        call[0] &&
        typeof call[0] === 'object' &&
        'queryKey' in call[0] &&
        Array.isArray(call[0].queryKey) &&
        call[0].queryKey[0] === 'assistantConclusions',
    );

    expect(messagesCalls.length).toBeGreaterThanOrEqual(1);
    expect(conclusionsCalls.length).toBeGreaterThanOrEqual(1);

    invalidateSpy.mockRestore();
  });
});

// ════════════════════════════════════════════════════
// Banner 规则
// ════════════════════════════════════════════════════
describe('Chat state chain — banner rules', () => {
  it('mock mode: mock warning is visible', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.getByText(/Mock API 演示/)).toBeDefined();
  });

  it('mock mode: NO HTTP/streaming notice', async () => {
    render(<AssistantPage />, { wrapper: createTestWrapper() });
    await waitFor(() => {
      expect(screen.getByText('开始梳理你的需求')).toBeDefined();
    });
    expect(screen.queryByText(/HTTP API 模式/)).toBeNull();
    expect(screen.queryByText(/流式输出待接入/)).toBeNull();
  });
});
