import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfigProvider } from 'antd';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '@/features/projects/context';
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
            <ProjectProvider>{children}</ProjectProvider>
          </MemoryRouter>
        </ConfigProvider>
      </QueryClientProvider>
    );
  };
}
