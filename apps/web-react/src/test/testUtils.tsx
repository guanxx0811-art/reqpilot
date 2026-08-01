import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfigProvider } from 'antd';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '@/features/projects/context';
import { BrainstormApiProvider } from '@/features/ai-assistant/context';
import { StoryApiProvider } from '@/features/ai-assistant/story-context';
import { RefinementApiProvider } from '@/features/ai-assistant/refinement-context';
import type { ReactNode } from 'react';

interface CreateWrapperOptions {
  initialRoute?: string;
}

export function createTestWrapper(opts: CreateWrapperOptions = {}) {
  const { initialRoute = '/' } = opts;
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

  return function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        <ConfigProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <BrainstormApiProvider>
              <StoryApiProvider>
                <RefinementApiProvider>
                  <ProjectProvider>{children}</ProjectProvider>
                </RefinementApiProvider>
              </StoryApiProvider>
            </BrainstormApiProvider>
          </MemoryRouter>
        </ConfigProvider>
      </QueryClientProvider>
    );
  };
}
