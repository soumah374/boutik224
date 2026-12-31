import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { renderApp } from '../../test/render';
import { referentialHandlers } from '../../test/shopMocks';

// Après un départ, l'accueil charge les référentiels.
beforeEach(() => server.use(...referentialHandlers));

describe('Profil', () => {
  it('redirige vers la connexion sans session', async () => {
    renderApp('/profil');
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('affiche un squelette puis le profil, sans violation axe', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, async () => {
        await delay(300);
        return HttpResponse.json(exampleProfile);
      }),
    );
    const { container } = renderApp('/profil', { withSession: true });
    // La page est chargée à la demande (lazy) : on attend son squelette.
    expect(await screen.findByRole('status', { name: 'Chargement du profil' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
    expect(screen.getByText('+224 ******56')).toBeInTheDocument();
    expect(screen.getByText('Client')).toBeInTheDocument();
    // La vitrine est lue après le profil : attendue avant l'analyse.
    await screen.findByRole('link', { name: 'Présenter mon activité' });
    expect(await axe(container)).toHaveNoViolations();
  });

  it('invite à renseigner le nom quand il est vide', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, full_name: '' })),
    );
    renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('heading', { name: 'Nom non renseigné' })).toBeInTheDocument();
  });

  it('propose de réessayer après une erreur serveur', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/me/`, () => {
        calls++;
        return calls < 2
          ? HttpResponse.json(apiError('server_error', 'Erreur interne.'), { status: 500 })
          : HttpResponse.json(exampleProfile);
      }),
    );
    renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
  });

  it("rafraîchit la session de façon transparente quand l'accès a expiré", async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer access-2'
          ? HttpResponse.json(exampleProfile)
          : HttpResponse.json(apiError('invalid_token', 'Session invalide ou expirée.'), {
              status: 401,
            }),
      ),
      http.post(`${API}/api/v1/auth/refresh/`, () =>
        HttpResponse.json({
          access: 'access-2',
          refresh: 'refresh-2',
          access_expires_in: 900,
          refresh_expires_in: 2592000,
        }),
      ),
    );
    const { services } = renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
    expect(services.tokens.getRefresh()).toBe('refresh-2');
  });

  it('renvoie à la connexion avec un message si la session est définitivement refusée', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        HttpResponse.json(apiError('invalid_token', 'Session invalide ou expirée.'), {
          status: 401,
        }),
      ),
      http.post(`${API}/api/v1/auth/refresh/`, () =>
        HttpResponse.json(apiError('invalid_token', 'Session invalide ou expirée.'), {
          status: 401,
        }),
      ),
    );
    const { services } = renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Votre session a expiré');
    expect(services.tokens.hasSession()).toBe(false);
  });

  it('se déconnecte : appelle le serveur, efface la session, retourne à l’accueil', async () => {
    let logoutCalls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/logout/`, () => {
        logoutCalls++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { services } = renderApp('/profil', { withSession: true });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    expect(
      await screen.findByRole('heading', { name: 'Trouvez les bonnes mains, près de chez vous.' }),
    ).toBeInTheDocument();
    expect(logoutCalls).toBe(1);
    expect(services.tokens.hasSession()).toBe(false);
  });

  it('se déconnecte quand même si le serveur répond 401 (session déjà morte)', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/logout/`, () =>
        HttpResponse.json(apiError('invalid_token', 'Session invalide.'), { status: 401 }),
      ),
      http.post(`${API}/api/v1/auth/refresh/`, () =>
        HttpResponse.json(apiError('invalid_token', 'Session invalide.'), { status: 401 }),
      ),
    );
    const { services } = renderApp('/profil', { withSession: true });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    await waitFor(() => expect(services.tokens.hasSession()).toBe(false));
    expect(
      await screen.findByRole('heading', { name: 'Trouvez les bonnes mains, près de chez vous.' }),
    ).toBeInTheDocument();
  });

  it('se déconnecte localement même sans réseau', async () => {
    server.use(http.post(`${API}/api/v1/auth/logout/`, () => HttpResponse.error()));
    const { services } = renderApp('/profil', { withSession: true });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    expect(
      await screen.findByRole('heading', { name: 'Trouvez les bonnes mains, près de chez vous.' }),
    ).toBeInTheDocument();
    expect(services.tokens.hasSession()).toBe(false);
  });
});

describe('Profil hors ligne', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });

  it('sans données : dit qu’il faut le réseau, sans squelette sans fin', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.error()),
      http.get(`${API}/api/v1/me/consents/`, () => HttpResponse.error()),
      http.get(`${API}/api/v1/auth/devices/`, () => HttpResponse.error()),
    );
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    renderApp('/profil', { withSession: true });
    expect(
      await screen.findByText('Hors ligne. Cet écran a besoin du réseau.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('status', { name: /^Chargement/ })).not.toBeInTheDocument();
  });

  it('sans données : « Se déconnecter » reste disponible et ferme la session tout de suite', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.error()),
      http.post(`${API}/api/v1/auth/logout/`, () => HttpResponse.error()),
    );
    const { services } = renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { name: 'Apparence' });
    // Coupure après l'ouverture : TanStack Query met alors en attente ce qui ne dit pas le contraire.
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    await screen.findByText('Hors ligne. Cet écran a besoin du réseau.');
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }));
    await waitFor(() => expect(services.tokens.hasSession()).toBe(false));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/));
  });
});
