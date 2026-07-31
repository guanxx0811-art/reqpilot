import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfigProvider, App as AntApp } from 'antd';
import { BrowserRouter } from 'react-router-dom';
import type { ReactNode } from 'react';
import { themeConfig } from '@/styles/theme';
import { ProjectProvider } from '@/features/projects/context';
import { BrainstormApiProvider } from '@/features/ai-assistant/context';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <ConfigProvider theme={themeConfig}>
        <AntApp>
          <BrowserRouter>
            <BrainstormApiProvider>
              <ProjectProvider>
                {children}
              </ProjectProvider>
            </BrainstormApiProvider>
          </BrowserRouter>
        </AntApp>
      </ConfigProvider>
    </QueryClientProvider>
  );
}
