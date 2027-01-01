import type { ReactNode } from 'react';
import { act, cleanup, render } from '@testing-library/react';
import {
  MemoryRouter,
  type MemoryRouterProps,
  type NavigateFunction,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { AppProviders } from '../app/AppProviders';
import { createServices, type Services } from '../app/services';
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

/** Adresse courante, lisible par les tests ; donne aussi le retour arrière. */
function LocationProbe({ history }: { history: { navigate?: NavigateFunction } }) {
  history.navigate = useNavigate();
  const { pathname, search, hash } = useLocation();
  return <output data-testid="location" hidden>{`${pathname}${search}${hash}`}</output>;
}

/**
 * Une requête en attente de nouvelle tentative survit à la page de son test : son attente ne finit
 * plus, et sans session elle ne peut plus demander de rafraîchissement au serveur simulé du suivant.
 */
const opened: Services[] = [];
let generation = 0;
afterEach(() => {
  generation++;
  cleanup();
  opened.splice(0).forEach((services) => services.tokens.clear());
});

const realSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Attente entre deux tentatives, abandonnée avec le test qui l'a commencée. */
function testSleep(sleep = realSleep) {
  const mine = generation;
  return (ms: number) =>
    new Promise<void>((resolve) => {
      void sleep(ms).then(() => {
        if (generation === mine) resolve();
      });
    });
}

export function renderApp(
  route: NonNullable<MemoryRouterProps['initialEntries']>[number] = '/',
  options: {
    storage?: Storage;
    tabStorage?: Storage;
    withSession?: boolean;
    sleep?: (ms: number) => Promise<void>;
    /** Appareil neuf : l'accueil des nouveaux venus (FE-044) n'est pas déjà vu. */
    firstVisit?: boolean;
  } = {},
) {
  const storage = options.storage ?? memoryStorage();
  const tabStorage = options.tabStorage ?? memoryStorage();
  const services = createServices({
    baseUrl: API,
    storage,
    tabStorage,
    timeoutMs: 2000,
    sleep: testSleep(options.sleep),
  });
  opened.push(services);
  // Les autres tests partent d'une personne qui a déjà vu l'accueil des nouveaux venus : l'écran
  // n'est jamais dû. `services.ts` note quand même la clé pour une session (il garde sa référence).
  if (!options.firstVisit) services.welcome = { due: () => false, done: () => undefined };
  if (options.withSession) services.tokens.set({ access: 'access-1', refresh: 'refresh-1' });
  const history: { navigate?: NavigateFunction } = {};
  const view = render(
    // Comme dans `main.tsx`.
    <MemoryRouter initialEntries={[route]} useTransitions={false}>
      <AppProviders services={services}>
        <AppRoutes />
        <LocationProbe history={history} />
      </AppProviders>
    </MemoryRouter>,
  );
  /** Bouton « retour » du téléphone. */
  const back = () => act(async () => void history.navigate!(-1));
  /** Autre entrée d'historique, comme une ancre ou un retour en avant. */
  const visit = (to: string) => act(async () => void history.navigate!(to));
  return { ...view, services, storage, tabStorage, back, visit };
}

/** Rend un composant isolé avec les services (client API simulé par MSW) et une session. */
export function renderWithServices(ui: ReactNode, options: { withSession?: boolean } = {}) {
  const services = createServices({
    baseUrl: API,
    storage: memoryStorage(),
    tabStorage: memoryStorage(),
    timeoutMs: 2000,
    sleep: testSleep(),
  });
  opened.push(services);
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
