import { createContext, useContext, useRef, type ReactNode } from 'react';
import type { BrainstormAssistantApi } from './api/interface';
import { createMockBrainstormAssistantApi } from './api/mock';

const BrainstormApiContext = createContext<BrainstormAssistantApi | null>(null);

export function BrainstormApiProvider({ children }: { children: ReactNode }) {
  const api = useRef<BrainstormAssistantApi>(
    createMockBrainstormAssistantApi('empty'),
  ).current;
  return (
    <BrainstormApiContext.Provider value={api}>
      {children}
    </BrainstormApiContext.Provider>
  );
}

export function useBrainstormApi(): BrainstormAssistantApi {
  const ctx = useContext(BrainstormApiContext);
  if (!ctx) throw new Error('useBrainstormApi must be used within BrainstormApiProvider');
  return ctx;
}
