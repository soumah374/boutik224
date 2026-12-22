import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { ServicesContext } from './ServicesContext';
import type { Services } from './services';

export function AppProviders({ services, children }: { services: Services; children: ReactNode }) {
  // Les nouvelles tentatives réseau sont déjà gérées par le client API (GET idempotents).
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: false, refetchOnWindowFocus: false, staleTime: 30_000 },
        },
      }),
  );
  return (
    <ServicesContext.Provider value={services}>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </ServicesContext.Provider>
  );
}
