/** FE-023 : visites d'une vitrine publique et clics de contact, signalés à l'API. */
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { StrictMode } from 'react';
import { MemoryRouter, Route, Routes, useNavigate, type NavigateFunction } from 'react-router-dom';
import { AppProviders } from '../../app/AppProviders';
import { createServices, type Services } from '../../app/services';
import '../../i18n';
import { memoryStorage } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import PublicShopPage from './PublicShopPage';

const SHOP = `${API}/api/v1/shops/:id/`;
const INTERACTIONS = `${API}/api/v1/shops/:id/interactions/`;

interface Signal {
  shop: string;
  kind: unknown;
  auth: string | null;
}

let signals: Signal[] = [];
let reads = 0;
/** Ce que le navigateur aurait fait du clic : `true` s'il a été retenu par la page. */
let prevented: boolean[] = [];

const kinds = () => signals.map((signal) => signal.kind);
const accepted = () => new HttpResponse(null, { status: 202 });

function answerSignals(respond: () => Response | Promise<Response> = accepted) {
  server.use(
    http.post(INTERACTIONS, async ({ request, params }) => {
      const { kind } = (await request.json()) as { kind: unknown };
      signals.push({ shop: String(params.id), kind, auth: request.headers.get('Authorization') });
      return respond();
    }),
  );
}

function serveShop(respond?: () => Response | Promise<Response>) {
  server.use(
    http.get(SHOP, ({ params }) => {
      reads++;
      return (
        respond?.() ??
        HttpResponse.json({ ...exampleShop, id: Number(params.id), status: 'active' })
      );
    }),
  );
}

const failShop = (status: number, code: string) =>
  serveShop(() => HttpResponse.json(apiError(code, 'x'), { status }));

const history: { navigate?: NavigateFunction } = {};
function Probe() {
  history.navigate = useNavigate();
  return null;
}

interface Options {
  path?: string;
  storage?: Storage;
  tabStorage?: Storage;
  strict?: boolean;
  fictitious?: boolean;
  timeoutMs?: number;
  signedIn?: (services: Services) => void;
}

function renderShop(options: Options = {}) {
  const storage = options.storage ?? memoryStorage();
  const tabStorage = options.tabStorage ?? memoryStorage();
  const services = createServices({
    baseUrl: API,
    storage,
    tabStorage,
    timeoutMs: options.timeoutMs ?? 2000,
  });
  options.signedIn?.(services);
  const page = (
    <MemoryRouter initialEntries={[options.path ?? '/shops/7']}>
      <AppProviders services={services}>
        <Routes>
          <Route
            path="/shops/:shopId"
            element={
              <PublicShopPage
                demo={null}
                demoShop={null}
                fictitious={options.fictitious ?? false}
              />
            }
          />
        </Routes>
        <Probe />
      </AppProviders>
    </MemoryRouter>
  );
  const view = render(options.strict ? <StrictMode>{page}</StrictMode> : page);
  return { ...view, services, storage, tabStorage };
}

const title = () => screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
const call = () => screen.getByRole('link', { name: 'Appeler' });
const whatsapp = () => screen.getByRole('link', { name: 'WhatsApp' });
/** Laisse le temps à une requête de trop de partir. */
const settle = () => act(() => delay(60));

function setOnline(value: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(value);
  act(() => void window.dispatchEvent(new Event(value ? 'online' : 'offline')));
}

/** jsdom ne navigue pas : on note l'état du clic, puis on l'arrête là. */
const watchClick = (event: MouseEvent) => {
  if (!(event.target as Element).closest('a')) return;
  prevented.push(event.defaultPrevented);
  event.preventDefault();
};

beforeEach(() => {
  signals = [];
  reads = 0;
  prevented = [];
  server.use(...referentialHandlers);
  serveShop();
  answerSignals();
  document.addEventListener('click', watchClick);
});
afterEach(() => {
  document.removeEventListener('click', watchClick);
  setOnline(true);
  vi.restoreAllMocks();
});

describe('vue d’une vitrine', () => {
  it('signalée une fois à l’affichage, en visiteur', async () => {
    renderShop();
    await title();
    await waitFor(() => expect(signals).toEqual([{ shop: '7', kind: 'view', auth: null }]));
  });

  it('en StrictMode, une seule fois', async () => {
    renderShop({ strict: true });
    await title();
    await settle();
    expect(kinds()).toEqual(['view']);
  });

  it('ni un re-rendu ni une relecture en arrière-plan ne la répètent', async () => {
    renderShop();
    await title();
    await waitFor(() => expect(signals).toHaveLength(1));
    await userEvent.click(screen.getByRole('button', { name: 'Voir tous les horaires' }));
    setOnline(false);
    setOnline(true);
    await waitFor(() => expect(reads).toBe(2));
    await settle();
    expect(kinds()).toEqual(['view']);
  });

  it('une relecture en échec puis réussie ne la répète pas ; le contact reste compté', async () => {
    renderShop();
    await title();
    await waitFor(() => expect(signals).toHaveLength(1));
    failShop(500, 'server_error');
    setOnline(false);
    setOnline(true);
    await screen.findByRole('alert', undefined, { timeout: 4000 });
    // La vitrine à l'écran a été obtenue du serveur pendant cet affichage.
    await userEvent.click(call());
    serveShop();
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
    await settle();
    expect(kinds()).toEqual(['view', 'call']);
  });

  it('passer à une autre vitrine signale la nouvelle, et revenir la première de nouveau', async () => {
    renderShop();
    await waitFor(() => expect(signals).toHaveLength(1));
    await act(async () => void history.navigate!('/shops/8'));
    await waitFor(() => expect(signals).toHaveLength(2));
    await act(async () => void history.navigate!('/shops/7'));
    await waitFor(() => expect(signals).toHaveLength(3));
    await settle();
    expect(signals.map((signal) => signal.shop)).toEqual(['7', '8', '7']);
  });

  it('retour sur une vitrine en cache : rien avant la réponse du serveur, puis la vue', async () => {
    renderShop();
    await waitFor(() => expect(signals).toHaveLength(1));
    await act(async () => void history.navigate!('/shops/8'));
    await waitFor(() => expect(signals).toHaveLength(2));
    signals = [];
    let release = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    serveShop(async () => {
      await gate;
      return HttpResponse.json({ ...exampleShop, id: 7, status: 'active' });
    });
    await act(async () => void history.navigate!('/shops/7'));
    // La vitrine est déjà à l'écran, tirée du cache.
    await title();
    await userEvent.click(call());
    await settle();
    expect(signals).toEqual([]);
    release();
    await waitFor(() => expect(signals).toEqual([{ shop: '7', kind: 'view', auth: null }]));
    await settle();
    expect(kinds()).toEqual(['view']);
  });

  it.each([
    ['introuvable', () => failShop(404, 'not_found')],
    ['en panne', () => failShop(500, 'server_error')],
    ['non active', () => serveShop(() => HttpResponse.json({ ...exampleShop }))],
    ['inexploitable', () => serveShop(() => HttpResponse.json({ surprise: true }))],
  ])('vitrine %s : rien', async (_name, arrange) => {
    arrange();
    renderShop();
    await waitFor(() => expect(reads).toBeGreaterThan(0));
    await settle();
    expect(signals).toEqual([]);
  });
});

describe('copie gardée sur le téléphone', () => {
  /** Une première visite remplit la copie, puis les compteurs repartent de zéro. */
  async function visited() {
    const first = renderShop();
    await title();
    await waitFor(() => expect(signals).toHaveLength(1));
    first.unmount();
    signals = [];
    reads = 0;
    return first.storage;
  }

  it('lancée hors ligne : ni vue ni clic ; relue avec le réseau, la vue est signalée', async () => {
    const storage = await visited();
    setOnline(false);
    serveShop(() => HttpResponse.error());
    renderShop({ storage, timeoutMs: 40 });
    await title();
    // Les nouvelles tentatives de la lecture épuisées.
    await waitFor(() => expect(reads).toBe(3), { timeout: 4000 });
    await userEvent.click(call());
    await userEvent.click(whatsapp());
    await settle();
    expect(signals).toEqual([]);
    serveShop();
    setOnline(true);
    await userEvent.click(await screen.findByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(kinds()).toEqual(['view']));
  });

  it('réseau coupé en cours de route : rien, puis la vue dès la relecture au retour', async () => {
    const storage = await visited();
    renderShop({ storage, path: '/shops/8' });
    await waitFor(() => expect(signals).toHaveLength(1));
    signals = [];
    setOnline(false);
    await act(async () => void history.navigate!('/shops/7'));
    await title();
    await userEvent.click(call());
    await settle();
    expect(signals).toEqual([]);
    setOnline(true);
    await waitFor(() => expect(signals).toEqual([{ shop: '7', kind: 'view', auth: null }]));
  });

  it('en panne : ni vue ni clic ; « Réessayer » avec succès signale la vue', async () => {
    const storage = await visited();
    failShop(500, 'server_error');
    renderShop({ storage });
    await screen.findByRole('alert');
    await userEvent.click(call());
    await settle();
    expect(signals).toEqual([]);
    serveShop();
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(kinds()).toEqual(['view']));
  });

  it('en attente de la réponse : rien avant qu’elle arrive', async () => {
    const storage = await visited();
    let release = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    serveShop(async () => {
      await gate;
      return HttpResponse.json({ ...exampleShop, status: 'active' });
    });
    renderShop({ storage });
    await title();
    await settle();
    expect(signals).toEqual([]);
    release();
    await waitFor(() => expect(kinds()).toEqual(['view']));
  });

  it('vitrine retirée depuis : rien', async () => {
    const storage = await visited();
    failShop(404, 'not_found');
    renderShop({ storage });
    await screen.findByRole('heading', { name: 'Vitrine introuvable' });
    await settle();
    expect(signals).toEqual([]);
  });
});

describe('contacts', () => {
  async function ready(options: Options = {}) {
    const view = renderShop(options);
    await title();
    await waitFor(() => expect(signals).toHaveLength(1));
    signals = [];
    return view;
  }

  it('« Appeler » signale `call`, « WhatsApp » signale `whatsapp`, sans retenir le lien', async () => {
    const user = userEvent.setup();
    await ready();
    await user.click(call());
    await waitFor(() => expect(kinds()).toEqual(['call']));
    await user.click(whatsapp());
    await waitFor(() => expect(kinds()).toEqual(['call', 'whatsapp']));
    expect(prevented).toEqual([false, false]);
    expect(call()).toHaveAttribute('href', 'tel:+224622123456');
    expect(whatsapp()).toHaveAttribute('href', 'https://wa.me/224622123456');
  });

  it('au clavier aussi', async () => {
    const user = userEvent.setup();
    await ready();
    call().focus();
    await user.keyboard('{Enter}');
    await waitFor(() => expect(kinds()).toEqual(['call']));
  });

  it('vue et clics partent avec `keepalive`, pour survivre à l’arrière-plan', async () => {
    const sent = vi.spyOn(globalThis, 'fetch');
    const user = userEvent.setup();
    await ready();
    await user.click(call());
    await user.click(whatsapp());
    await waitFor(() => expect(signals).toHaveLength(2));
    const keepalive = sent.mock.calls
      .filter(([url]) => String(url).endsWith('/interactions/'))
      .map(([, init]) => init?.keepalive);
    expect(keepalive).toEqual([true, true, true]);
  });

  it('le lien s’ouvre sans attendre la réponse', async () => {
    const user = userEvent.setup();
    await ready();
    answerSignals(() => new Promise<never>(() => undefined));
    await user.click(call());
    expect(prevented).toEqual([false]);
    await waitFor(() => expect(kinds()).toEqual(['call']));
  });
});

describe('un échec ne se voit pas', () => {
  const failures: [string, () => Response | Promise<Response>][] = [
    ...[400, 401, 404, 429, 500, 503].map((status): [string, () => Response] => [
      String(status),
      () => HttpResponse.json(apiError('x', 'x'), { status }),
    ]),
    ['coupure', () => HttpResponse.error()],
    ['délai dépassé', () => new Promise<never>(() => undefined)],
  ];

  it.each(failures)('%s : un envoi par signalement, rien à l’écran', async (_name, respond) => {
    answerSignals(respond);
    renderShop({ timeoutMs: 40 });
    await title();
    await waitFor(() => expect(signals).toHaveLength(1));
    await userEvent.click(call());
    await settle();
    expect(kinds()).toEqual(['view', 'call']);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(call()).toBeInTheDocument();
  });
});

describe('session', () => {
  it('connecté : le jeton accompagne le signalement, le propriétaire sera reconnu', async () => {
    renderShop({
      signedIn: ({ tokens }) => tokens.set({ access: 'access-1', refresh: 'refresh-1' }),
    });
    await waitFor(() => expect(signals.map((signal) => signal.auth)).toEqual(['Bearer access-1']));
  });

  it('jeton expiré : ni rafraîchissement ni déconnexion', async () => {
    let refreshes = 0;
    server.use(
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        refreshes++;
        return HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 });
      }),
    );
    answerSignals(() => HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 }));
    const { services } = renderShop({
      signedIn: ({ tokens }) => tokens.set({ access: 'perime', refresh: 'refresh-1' }),
    });
    await waitFor(() => expect(signals).toHaveLength(1));
    await userEvent.click(call());
    await settle();
    expect(signals).toHaveLength(2);
    expect(refreshes).toBe(0);
    expect(services.tokens.getRefresh()).toBe('refresh-1');
    expect(services.sessionExpired.get()).toBe(false);
  });

  it('après un rechargement : signalé en visiteur, sans rafraîchir', async () => {
    // Un rafraîchissement ferait échouer le test : aucune réponse n'est prévue pour lui.
    let refreshes = 0;
    server.use(http.post(`${API}/api/v1/auth/refresh/`, () => (refreshes++, HttpResponse.error())));
    renderShop({ storage: memoryStorage({ 'boutik224.refresh': 'refresh-1' }) });
    await waitFor(() => expect(signals.map((signal) => signal.auth)).toEqual([null]));
    await settle();
    expect(refreshes).toBe(0);
  });
});

describe('démonstration', () => {
  it('numéros fictifs : ni vue ni clic', async () => {
    const user = userEvent.setup();
    renderShop({ fictitious: true });
    await title();
    await user.click(screen.getByRole('button', { name: 'Appeler' }));
    await user.click(screen.getByRole('button', { name: 'WhatsApp' }));
    await settle();
    expect(signals).toEqual([]);
  });
});

describe('aucune trace sur le téléphone', () => {
  const content = (storage: Storage) =>
    Array.from({ length: storage.length }, (_, i) => storage.key(i)!).map((key) => [
      key,
      storage.getItem(key)!.replace(/"at":\d+/g, ''),
    ]);

  it('les signalements n’écrivent rien dans le stockage', async () => {
    const { storage, tabStorage } = renderShop();
    await title();
    await screen.findByText('Couture et stylisme');
    await waitFor(() => expect(signals).toHaveLength(1));
    await settle();
    const before = [content(storage), content(tabStorage)];
    await userEvent.click(call());
    await userEvent.click(whatsapp());
    await settle();
    expect(kinds()).toEqual(['view', 'call', 'whatsapp']);
    expect([content(storage), content(tabStorage)]).toEqual(before);
    // La copie de la vitrine et celle des référentiels, qui existaient déjà : rien d'autre.
    const keys = before[0]!.map(([key]) => key!).filter((key) => !key.startsWith('boutik224.ref.'));
    expect(keys).toEqual(['boutik224.shops']);
    expect(before[1]).toEqual([]);
  });
});
