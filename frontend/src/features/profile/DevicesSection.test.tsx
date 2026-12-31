import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import {
  API,
  apiError,
  currentDevice,
  exampleDevices,
  revokedDevice,
  server,
} from '../../test/server';
import { renderApp } from '../../test/render';
import { referentialHandlers } from '../../test/shopMocks';

// Après un départ, l'accueil charge les référentiels.
beforeEach(() => server.use(...referentialHandlers));

const otherDevice = {
  id: '11111111-2222-4333-8444-555555555555',
  name: 'Samsung A14',
  created_at: '2026-12-10T09:00:00Z',
  last_login_at: '2026-12-19T09:00:00Z',
  last_seen_at: '2026-12-19T09:00:00Z',
  revoked: false,
  is_current: false,
};

const page = (...results: object[]) => ({ next: null, previous: null, results });

describe('Appareils connectés', () => {
  it('liste les appareils, avec le badge « Cet appareil » et la mention « Déconnecté »', async () => {
    renderApp('/profil', { withSession: true });
    const list = await screen.findByRole('list', { name: 'Appareils connectés' });
    const [current, revoked] = within(list).getAllByRole('listitem');
    expect(within(current!).getByText('Tecno Spark')).toBeInTheDocument();
    expect(within(current!).getByText('Cet appareil')).toBeInTheDocument();
    expect(within(revoked!).getByText('Appareil sans nom')).toBeInTheDocument();
    expect(within(revoked!).getByText('Déconnecté')).toBeInTheDocument();
    // Un appareil déjà révoqué n'offre pas de bouton de révocation.
    expect(within(revoked!).queryByRole('button')).not.toBeInTheDocument();
  });

  it('donne la dernière connexion, sans parler d’activité', async () => {
    const device = { ...otherDevice, last_seen_at: '2026-01-05T09:00:00Z' };
    server.use(http.get(`${API}/api/v1/auth/devices/`, () => HttpResponse.json(page(device))));
    renderApp('/profil', { withSession: true });
    const list = await screen.findByRole('list', { name: 'Appareils connectés' });
    expect(list).toHaveTextContent(/Dernière connexion : .*19.*2026/);
    expect(list).not.toHaveTextContent('activité');
  });

  it('affiche un message quand la liste est vide', async () => {
    server.use(http.get(`${API}/api/v1/auth/devices/`, () => HttpResponse.json(page())));
    renderApp('/profil', { withSession: true });
    expect(await screen.findByText('Aucun appareil connecté.')).toBeInTheDocument();
  });

  it('pagine par curseur avec « Charger plus »', async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get('cursor');
        seen.push(cursor);
        return cursor === null
          ? HttpResponse.json({
              next: `${API}/api/v1/auth/devices/?cursor=abc%3D`,
              previous: null,
              results: [currentDevice],
            })
          : HttpResponse.json(page(otherDevice));
      }),
    );
    renderApp('/profil', { withSession: true });
    await screen.findByText('Tecno Spark');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Charger plus' }));
    expect(await screen.findByText('Samsung A14')).toBeInTheDocument();
    expect(screen.getByText('Tecno Spark')).toBeInTheDocument();
    expect(seen).toEqual([null, 'abc=']);
    expect(screen.queryByRole('button', { name: 'Charger plus' })).not.toBeInTheDocument();
  });

  it('propose de réessayer quand la liste ne se charge pas', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, () => {
        calls++;
        return calls < 2
          ? HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 })
          : HttpResponse.json(exampleDevices);
      }),
    );
    renderApp('/profil', { withSession: true });
    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Réessayer les appareils' }));
    expect(await screen.findByText('Tecno Spark')).toBeInTheDocument();
  });

  it('déconnecte un autre appareil puis le marque comme déconnecté', async () => {
    let revoked = false;
    let deleted = '';
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, () =>
        HttpResponse.json(
          page(currentDevice, revoked ? { ...otherDevice, revoked: true } : otherDevice),
        ),
      ),
      http.delete(`${API}/api/v1/auth/devices/:id/`, ({ params }) => {
        deleted = String(params.id);
        revoked = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { services } = renderApp('/profil', { withSession: true });
    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Déconnecter Samsung A14' }));
    await waitFor(() => expect(deleted).toBe(otherDevice.id));
    const item = (await screen.findByText('Déconnecté')).closest('li')!;
    expect(within(item).getByText('Samsung A14')).toBeInTheDocument();
    expect(services.tokens.hasSession()).toBe(true);
  });

  it('traite un 404 comme « appareil déjà déconnecté » et recharge la liste', async () => {
    let listCalls = 0;
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, () => {
        listCalls++;
        return HttpResponse.json(
          listCalls === 1 ? page(currentDevice, otherDevice) : page(currentDevice),
        );
      }),
      http.delete(`${API}/api/v1/auth/devices/:id/`, () =>
        HttpResponse.json(apiError('not_found', 'Introuvable.'), { status: 404 }),
      ),
    );
    renderApp('/profil', { withSession: true });
    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Déconnecter Samsung A14' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Cet appareil n’existe plus');
    await waitFor(() => expect(screen.queryByText('Samsung A14')).not.toBeInTheDocument());
  });

  it("affiche une erreur compréhensible si la déconnexion de l'appareil échoue", async () => {
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, () =>
        HttpResponse.json(page(currentDevice, otherDevice)),
      ),
      http.delete(`${API}/api/v1/auth/devices/:id/`, () =>
        HttpResponse.json(apiError('rate_limited', 'Trop.'), {
          status: 429,
          headers: { 'Retry-After': '30' },
        }),
      ),
    );
    renderApp('/profil', { withSession: true });
    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Déconnecter Samsung A14' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Trop de tentatives');
    expect(screen.getByRole('button', { name: 'Déconnecter Samsung A14' })).toBeEnabled();
  });

  it("révoquer l'appareil courant équivaut à une déconnexion", async () => {
    let deleted = '';
    server.use(
      http.delete(`${API}/api/v1/auth/devices/:id/`, ({ params }) => {
        deleted = String(params.id);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { services } = renderApp('/profil', { withSession: true });
    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Déconnecter Tecno Spark' }));
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
    expect(deleted).toBe(currentDevice.id);
    expect(services.tokens.hasSession()).toBe(false);
  });

  it('déconnecter cet appareil ne dit pas « session expirée » et ne renvoie pas le jeton révoqué', async () => {
    // Comme le vrai serveur : après la révocation, l'accès et le rafraîchissement sont refusés.
    let revoked = false;
    let refreshes = 0;
    const refused = () => HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 });
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, () =>
        revoked
          ? refused()
          : HttpResponse.json({ next: null, previous: null, results: [currentDevice] }),
      ),
      http.delete(`${API}/api/v1/auth/devices/:id/`, () => {
        revoked = true;
        return new HttpResponse(null, { status: 204 });
      }),
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        if (!revoked) return HttpResponse.json({ access: 'access-2', refresh: 'refresh-2' });
        refreshes++;
        return refused();
      }),
    );
    renderApp('/profil', { withSession: true });
    await userEvent.click(
      await screen.findByRole('button', { name: `Déconnecter ${currentDevice.name}` }),
    );
    await screen.findByRole('heading', { level: 1, name: /connexion/i });
    expect(screen.queryByText(/session a expiré/i)).not.toBeInTheDocument();
    expect(refreshes).toBe(0);
  });

  it('est accessible', async () => {
    const { container } = renderApp('/profil', { withSession: true });
    await screen.findByText('Tecno Spark');
    // La vitrine est lue après le profil : attendue avant l'analyse.
    await screen.findByRole('link', { name: 'Présenter mon activité' });
    expect(await axe(container)).toHaveNoViolations();
    expect(revokedDevice.revoked).toBe(true);
  });
});
