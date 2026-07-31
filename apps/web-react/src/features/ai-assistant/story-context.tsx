import { createContext, useContext, useRef, type ReactNode } from 'react';
import type { UserStoryAssistantApi } from './api/story-interface';
import { createMockUserStoryAssistantApi } from './api/story-mock';

const StoryApiContext = createContext<UserStoryAssistantApi | null>(null);

export function StoryApiProvider({ children }: { children: ReactNode }) {
  const api = useRef<UserStoryAssistantApi>(
    createMockUserStoryAssistantApi('empty'),
  ).current;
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
