/** Une session qui finit n'a rien à laisser à la suivante, sur le même appareil. */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import '../i18n';
import { memoryStorage, renderApp } from '../test/render';
import { API, apiError, exampleProfile, server } from '../test/server';
import { exampleShop, referentialHandlers } from '../test/shopMocks';

const A = { ...exampleProfile, id: 1, full_name: 'Compte Alpha', role: 'pro' };
const B = { ...exampleProfile, id: 2, full_name: 'Compte Bravo', role: 'client' };

const pair = (who: 'a' | 'b') => ({
  access: `access-${who}`,
  refresh: `refresh-${who}`,
  access_expires_in: 900,
  refresh_expires_in: 2592000,
});

/** Chaque réponse dépend du jeton présenté ; `expired` : le serveur ne veut plus de A. */
let expired = false;
const whose = (request: Request) =>
  request.headers.get('Authorization') === 'Bearer access-b' ? B : A;
const refused = () => HttpResponse.json(apiError('token_not_valid', 'x'), { status: 401 });

beforeEach(() => {
  expired = false;
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, async ({ request }) => {
      if (expired && whose(request) === A) return refused();
      // Le second compte arrive lentement : rien du premier ne doit occuper l'attente.
      if (whose(request) === B) await delay(150);
      return HttpResponse.json(whose(request));
    }),
    http.patch(`${API}/api/v1/me/`, ({ request }) =>
      expired && whose(request) === A ? refused() : HttpResponse.json(whose(request)),
    ),
    http.get(`${API}/api/v1/shops/mine/`, ({ request }) =>
      whose(request) === A
        ? HttpResponse.json(exampleShop)
        : HttpResponse.json(apiError('not_found', 'x'), { status: 404 }),
    ),
    http.post(`${API}/api/v1/auth/refresh/`, async ({ request }) => {
      const { refresh } = (await request.json()) as { refresh: string };
      if (refresh === 'refresh-b') return HttpResponse.json(pair('b'));
      if (expired) return HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 });
      return HttpResponse.json(pair('a'));
    }),
    http.post(`${API}/api/v1/auth/verify/`, () =>
      HttpResponse.json({ ...pair('b'), is_new_user: false }),
    ),
    http.delete(`${API}/api/v1/me/`, () => new HttpResponse(null, { status: 204 })),
  );
});
afterEach(() => vi.restoreAllMocks());

const openAsA = (route = '/profil') =>
  renderApp(route, { storage: memoryStorage({ 'boutik224.refresh': 'refresh-a' }) });
const name = (who: typeof A) => screen.findByRole('heading', { name: who.full_name });
const vitrine = () =>
  within(screen.getByRole('navigation', { name: 'Navigation principale' })).getByRole('link', {
    name: 'Vitrine',
  });

const home = () => waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/));

async function signInAsB() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), '622 12 34 56');
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
  await user.click(screen.getByRole('button', { name: 'Se connecter' }));
}

/** Rien du compte A à l'écran, ni maintenant ni une fois B arrivé. */
async function onlyB() {
  expect(screen.queryByText(A.full_name)).not.toBeInTheDocument();
  expect(screen.queryByDisplayValue(A.full_name)).not.toBeInTheDocument();
  expect(vitrine()).toHaveAttribute('href', '/vitrines');
  await name(B);
  expect(screen.queryByText(A.full_name)).not.toBeInTheDocument();
  expect(screen.queryByDisplayValue(A.full_name)).not.toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Ma vitrine' })).not.toBeInTheDocument();
}

describe('compte suivant sur le même appareil', () => {
  it('après une session expirée (refresh refusé)', async () => {
    openAsA();
    await name(A);
    expired = true;
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    await screen.findByRole('heading', { name: 'Connexion' });
    expect(vitrine()).toHaveAttribute('href', '/shops/demo-aissatou');
    await signInAsB();
    await onlyB();
  });

  it('après une déconnexion', async () => {
    openAsA();
    await name(A);
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }));
    await home();
    await userEvent.click(await screen.findByRole('link', { name: 'Profil' }));
    await signInAsB();
    await onlyB();
  });

  it('après la suppression du compte', async () => {
    openAsA();
    await name(A);
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer mon compte' }));
    await userEvent.click(screen.getByRole('checkbox', { name: /Je comprends/ }));
    const dialog = screen.getByRole('alertdialog');
    await userEvent.click(within(dialog).getAllByRole('button')[0]!);
    await home();
    await userEvent.click(await screen.findByRole('link', { name: 'Profil' }));
    await signInAsB();
    await onlyB();
  });

  it('connexion d’un autre compte, sans déconnexion', async () => {
    const { services } = openAsA();
    await name(A);
    act(() => services.tokens.set(pair('b')));
    await onlyB();
  });

  it('la vitrine du précédent n’est pas montrée', async () => {
    const { services } = openAsA('/vitrine');
    await screen.findByRole('heading', { name: exampleShop.name });
    act(() => services.tokens.set(pair('b')));
    expect(screen.queryByText(exampleShop.name)).not.toBeInTheDocument();
    // B est un client : « Ma vitrine » le lui dit, sans rien de la vitrine de A.
    await screen.findByText('Seuls les comptes professionnels peuvent créer une vitrine.');
  });

  it('une réponse tardive de l’ancienne session n’est pas reprise', async () => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    let asked = 0;
    server.use(
      http.get(`${API}/api/v1/me/`, async ({ request }) => {
        if (whose(request) === A) {
          asked++;
          await held;
        }
        return HttpResponse.json(whose(request));
      }),
    );
    const { services } = openAsA();
    await waitFor(() => expect(asked).toBe(1));
    act(() => services.tokens.set(pair('b')));
    await name(B);
    release();
    await act(() => delay(50));
    expect(screen.queryByText(A.full_name)).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: B.full_name })).toBeInTheDocument();
  });

  it('une modification restée en attente hors ligne ne part pas sous le compte suivant', async () => {
    let sent = 0;
    server.use(
      http.patch(`${API}/api/v1/me/`, ({ request }) => {
        sent++;
        return HttpResponse.json(whose(request));
      }),
    );
    const { services } = openAsA();
    await name(A);
    act(() => void window.dispatchEvent(new Event('offline')));
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    act(() => services.tokens.set(pair('b')));
    act(() => void window.dispatchEvent(new Event('online')));
    await name(B);
    await act(() => delay(50));
    expect(sent).toBe(0);
  });
});

describe('changement fait dans un autre onglet', () => {
  /** Ce qu'un autre onglet écrit, puis l'événement que celui-ci reçoit. */
  function fromOtherTab(storage: Storage, values: Record<string, string | null>) {
    for (const [key, value] of Object.entries(values))
      if (value === null) storage.removeItem(key);
      else storage.setItem(key, value);
    act(() => {
      for (const [key, newValue] of Object.entries(values))
        window.dispatchEvent(new StorageEvent('storage', { key, newValue }));
    });
  }

  it('autre compte connecté : cet onglet passe au nouveau, sans rien de l’ancien', async () => {
    const { storage } = openAsA();
    await name(A);
    fromOtherTab(storage, { 'boutik224.session': 'autre', 'boutik224.refresh': 'refresh-b' });
    await onlyB();
  });

  it('déconnexion : cet onglet se ferme aussi', async () => {
    const { storage } = openAsA();
    await name(A);
    fromOtherTab(storage, { 'boutik224.session': null, 'boutik224.refresh': null });
    await screen.findByRole('heading', { name: 'Connexion' });
    expect(screen.queryByText(A.full_name)).not.toBeInTheDocument();
  });
});
