import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState, useSyncExternalStore, type ReactNode } from 'react';
import { ServicesContext } from './ServicesContext';
import type { Services } from './services';

// Les nouvelles tentatives réseau sont déjà gérées par le client API (GET idempotents).
const createQueryClient = () =>
  new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false, staleTime: 30_000 } },
  });

/**
 * Un cache par session. À chaque connexion ou fin de session, tout l'écran repart avec un cache
 * neuf : ni données lues, ni saisies, ni mémoires de liste, et les réponses encore attendues ou les
 * envois en attente de la session précédente restent sans effet.
 */
function SessionScope({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient);
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

export function AppProviders({ services, children }: { services: Services; children: ReactNode }) {
  const session = useSyncExternalStore(services.tokens.subscribe, services.tokens.sessionId);
  return (
    <ServicesContext.Provider value={services}>
      <SessionScope key={session}>{children}</SessionScope>
    </ServicesContext.Provider>
  );
}
