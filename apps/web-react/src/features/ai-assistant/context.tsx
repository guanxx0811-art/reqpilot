import { createContext, useContext, useRef, type ReactNode } from 'react';
import type { BrainstormAssistantApi } from './api/interface';
import { createMockBrainstormAssistantApi } from './api/mock';
import { HttpBrainstormAssistantApi } from './api/http';
import { getApiMode } from './api/http-client';

export const BrainstormApiContext = createContext<BrainstormAssistantApi | null>(null);

function createBrainstormApi(): BrainstormAssistantApi {
  if (getApiMode() === 'http') {
    return new HttpBrainstormAssistantApi();
  }
  return createMockBrainstormAssistantApi('empty');
}

export function BrainstormApiProvider({ children }: { children: ReactNode }) {
  const api = useRef<BrainstormAssistantApi>(createBrainstormApi()).current;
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
