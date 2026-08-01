import { createContext, useContext, useRef, type ReactNode } from 'react';
import type { UserStoryAssistantApi } from './api/story-interface';
import { createMockUserStoryAssistantApi } from './api/story-mock';
import { HttpUserStoryAssistantApi } from './api/story-http';
import { getApiMode } from './api/http-client';

const StoryApiContext = createContext<UserStoryAssistantApi | null>(null);

// eslint-disable-next-line react-refresh/only-export-components
export { setActiveStorySessionId, getActiveStorySessionId } from './api/story-session';

function createStoryApi(): UserStoryAssistantApi {
  if (getApiMode() === 'http') {
    return new HttpUserStoryAssistantApi();
  }
  return createMockUserStoryAssistantApi('empty');
}

export function StoryApiProvider({ children }: { children: ReactNode }) {
  const api = useRef<UserStoryAssistantApi>(createStoryApi()).current;
  return (
    <StoryApiContext.Provider value={api}>
      {children}
    </StoryApiContext.Provider>
  );
}

export function useStoryApi(): UserStoryAssistantApi {
  const ctx = useContext(StoryApiContext);
  if (!ctx) throw new Error('useStoryApi must be used within StoryApiProvider');
  return ctx;
}
