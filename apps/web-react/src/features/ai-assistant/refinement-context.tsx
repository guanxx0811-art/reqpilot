import { createContext, useContext, useMemo, type ReactNode } from 'react';
import type { UserStoryRefinementApi } from './api/refinement-interface';
import { createMockUserStoryRefinementApi } from './api/refinement-mock';
import { HttpUserStoryRefinementApi } from './api/refinement-http';
import { getApiMode } from './api/http-client';
import { useStorySessionIdGetter } from './story-context';
import type { StoryMockState } from './story-labels';
import { createEmptyStoryState } from './story-labels';

// ── API Context ──

const RefinementApiContext = createContext<UserStoryRefinementApi | null>(null);

// ── Provider ──

/**
 * RefinementApiProvider 嵌套在 StoryApiProvider 下方。
 * 读取 StorySessionContext 的 session getter，注入 HTTP adapter。
 * Mock 模式与 UserStoryAssistantApi 共享内存状态（暂时使用独立 state）。
 */
export function RefinementApiProvider({ children }: { children: ReactNode }) {
  const getSessionId = useStorySessionIdGetter();

  const api = useMemo<UserStoryRefinementApi>(() => {
    if (getApiMode() === 'http') {
      const adapter = new HttpUserStoryRefinementApi();
      adapter.setSessionIdGetter(getSessionId);
      return adapter;
    }
    // Mock mode: use independent state for now
    const mockState: StoryMockState = createEmptyStoryState();
    return createMockUserStoryRefinementApi(mockState, 'success');
  }, [getSessionId]);

  return (
    <RefinementApiContext.Provider value={api}>
      {children}
    </RefinementApiContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useRefinementApi(): UserStoryRefinementApi {
  const ctx = useContext(RefinementApiContext);
  if (!ctx) throw new Error('useRefinementApi must be used within RefinementApiProvider');
  return ctx;
}
