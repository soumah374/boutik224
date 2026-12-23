import type { ReactNode } from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter, type MemoryRouterProps, useLocation } from 'react-router-dom';
import { AppProviders } from '../app/AppProviders';
import { createServices } from '../app/services';
import { AppRoutes } from '../routes/AppRoutes';
import { API } from './server';

export function memoryStorage(initial: Record<string, string> = {}): Storage {
  const m = new Map(Object.entries(initial));
  return {
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
    clear: () => m.clear(),
    key: (i: number) => [...m.keys()][i] ?? null,
    get length() {
      return m.size;
    },
  };
}

/** Adresse courante, lisible par les tests. */
function LocationProbe() {
  const { pathname, search, hash } = useLocation();
  return <output data-testid="location" hidden>{`${pathname}${search}${hash}`}</output>;
}

export function renderApp(
  route: NonNullable<MemoryRouterProps['initialEntries']>[number] = '/',
  options: { storage?: Storage; withSession?: boolean } = {},
) {
  const storage = options.storage ?? memoryStorage();
  const services = createServices({ baseUrl: API, storage, timeoutMs: 2000 });
  if (options.withSession) services.tokens.set({ access: 'access-1', refresh: 'refresh-1' });
  const view = render(
    <MemoryRouter initialEntries={[route]}>
      <AppProviders services={services}>
        <AppRoutes />
        <LocationProbe />
      </AppProviders>
    </MemoryRouter>,
  );
  return { ...view, services, storage };
}

/** Rend un composant isolé avec les services (client API simulé par MSW) et une session. */
export function renderWithServices(ui: ReactNode, options: { withSession?: boolean } = {}) {
  const services = createServices({ baseUrl: API, storage: memoryStorage(), timeoutMs: 2000 });
  if (options.withSession !== false) {
    services.tokens.set({ access: 'access-1', refresh: 'refresh-1' });
  }
  const view = render(
    <MemoryRouter>
      <AppProviders services={services}>{ui}</AppProviders>
    </MemoryRouter>,
  );
  return { ...view, services };
}
