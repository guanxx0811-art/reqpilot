import { createContext, useContext, useRef, type ReactNode } from 'react';
import type { UserStoryAssistantApi } from './api/story-interface';
import { createMockUserStoryAssistantApi } from './api/story-mock';
import { HttpUserStoryAssistantApi } from './api/story-http';
import { getApiMode } from './api/http-client';
import { StoryApiError } from './api/story-errors';

// ── API Context ──

const StoryApiContext = createContext<UserStoryAssistantApi | null>(null);

// ── Active Session Context ──
// 两个独立 Context：getter（供 adapter 读取）和 setter（供 UI 写入）。
// ref 确保 adapter 始终读取最新值，setter 更新不触发 adapter 重渲染。

const StorySessionContext = createContext<(() => string) | null>(null);
const SetStorySessionContext = createContext<((id: string | null) => void) | null>(null);

/** UI 组件使用：在选中 session 变化时调用 */
// eslint-disable-next-line react-refresh/only-export-components
export function useSetStorySessionId(): (sessionId: string | null) => void {
  const setter = useContext(SetStorySessionContext);
  if (!setter) throw new Error('useSetStorySessionId must be used within StoryApiProvider');
  return setter;
}

/** HTTP adapter 内部使用：每次需要 session_id 时调用 getter */
// eslint-disable-next-line react-refresh/only-export-components
export function useStorySessionIdGetter(): () => string {
  const getter = useContext(StorySessionContext);
  if (!getter) throw new Error('useStorySessionIdGetter must be used within StoryApiProvider');
  return getter;
}

// ── Provider ──

function createStoryApi(sessionIdRef: { current: string | null }): UserStoryAssistantApi {
  if (getApiMode() === 'http') {
    const adapter = new HttpUserStoryAssistantApi();
    adapter.setSessionIdGetter(() => {
      const id = sessionIdRef.current;
      if (!id) {
        // StoryApiError is imported lazily to avoid circular dependency
        // eslint-disable-next-line @typescript-eslint/no-require-imports
        const { StoryApiError } = require('./api/story-errors');
        throw new StoryApiError(
          'SESSION_NOT_FOUND',
          '没有活跃会话，请先选择或创建一个需求会话',
        );
      }
      return id;
    });
    return adapter;
  }
  return createMockUserStoryAssistantApi('empty');
}

export function StoryApiProvider({ children }: { children: ReactNode }) {
  const sessionIdRef = useRef<string | null>(null);

  const api = useRef<UserStoryAssistantApi>(createStoryApi(sessionIdRef)).current;

  // Stable getter — adapter calls this every time it needs session_id
  const getSessionId = useRef<() => string>(() => {
    const id = sessionIdRef.current;
    if (!id) {
      throw new StoryApiError(
        'SESSION_NOT_FOUND',
        '没有活跃会话，请先选择或创建一个需求会话',
      );
    }
    return id;
  }).current;

  // Page calls this when selectedSessionId changes
  const setSessionId = useRef<(id: string | null) => void>((id: string | null) => {
    sessionIdRef.current = id;
  }).current;

  return (
    <StorySessionContext.Provider value={getSessionId}>
      <SetStorySessionContext.Provider value={setSessionId}>
        <StoryApiContext.Provider value={api}>
          {children}
        </StoryApiContext.Provider>
      </SetStorySessionContext.Provider>
    </StorySessionContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useStoryApi(): UserStoryAssistantApi {
  const ctx = useContext(StoryApiContext);
  if (!ctx) throw new Error('useStoryApi must be used within StoryApiProvider');
  return ctx;
}
