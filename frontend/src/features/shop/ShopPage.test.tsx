import { act, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

beforeEach(() => server.use(...referentialHandlers));

const mine = (body: object, status = 200) =>
  http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(body, { status }));

const pro = http.get(`${API}/api/v1/me/`, () =>
  HttpResponse.json({ ...exampleProfile, role: 'pro' }),
);

describe('Ma vitrine', () => {
  it('compte d’équipe sans vitrine : expliqué, sans lien vers un formulaire', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        HttpResponse.json({ ...exampleProfile, role: 'moderator' }),
      ),
    );
    server.use(mine(apiError('not_found', 'Aucune vitrine.'), 404));
    const { container } = renderApp('/vitrine', { withSession: true });
    expect(
      await screen.findByText(/compte de l’équipe .+ ne peut pas ouvrir de vitrine/),
    ).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Créer ma vitrine' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('redirige vers la connexion sans session', async () => {
    renderApp('/vitrine');
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('affiche un squelette puis la vitrine, sans violation axe', async () => {
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, async () => {
        await delay(200);
        return HttpResponse.json(exampleShop);
      }),
    );
    const { container } = renderApp('/vitrine', { withSession: true });
    expect(await screen.findByRole('status', { name: 'Chargement de la vitrine' })).toBeVisible();
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(screen.getByText('Pas encore en ligne', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByText('Almamya, Kaloum')).toBeInTheDocument();
    expect(await screen.findByText('Couture et stylisme')).toBeInTheDocument();
    expect(screen.getByText('+224 622 12 34 56')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Voir tous les horaires' }));
    expect(screen.getByText(/08:00 – 18:00/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Modifier ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine/modifier',
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each([
    ['registered', 'Pas encore en ligne'],
    ['phone_verified', 'Pas encore en ligne'],
    ['active', 'En ligne'],
    ['suspended', 'Suspendue'],
    ['closed', 'Fermée'],
  ])('affiche le statut %s en français', async (status, label) => {
    server.use(mine({ ...exampleShop, status }));
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByText(label, { selector: 'p' })).toBeInTheDocument();
  });

  it('la couverture vue par le public est en tête de « Ma vitrine »', async () => {
    server.use(mine(exampleShop));
    renderApp('/vitrine', { withSession: true });
    const cover = await screen.findByRole('img', { name: 'Photo principale de Atelier Mariama' });
    expect(cover).toHaveAttribute('src', exampleShop.photos[0]!.images['600'].url);
  });

  it('propose le lien WhatsApp fourni par le serveur', async () => {
    server.use(mine(exampleShop));
    renderApp('/vitrine', { withSession: true });
    const link = await screen.findByRole('link', { name: /WhatsApp/ });
    expect(link).toHaveAttribute('href', 'https://wa.me/224622123456');
    expect(link).toHaveAttribute('rel', expect.stringContaining('noopener'));
  });

  it("n'affiche pas un lien WhatsApp inattendu", async () => {
    server.use(mine({ ...exampleShop, whatsapp_url: 'javascript:alert(1)' }));
    renderApp('/vitrine', { withSession: true });
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(screen.queryByRole('link', { name: /WhatsApp/ })).not.toBeInTheDocument();
  });

  it('une vitrine fermée ne peut plus être modifiée', async () => {
    server.use(mine({ ...exampleShop, status: 'closed' }));
    renderApp('/vitrine', { withSession: true });
    await screen.findByText('Fermée');
    expect(screen.queryByRole('link', { name: 'Modifier ma vitrine' })).not.toBeInTheDocument();
  });

  it('invite un professionnel sans vitrine à la créer (404)', async () => {
    server.use(mine(apiError('not_found', 'Aucune vitrine.'), 404), pro);
    const { container } = renderApp('/vitrine', { withSession: true });
    expect(
      await screen.findByRole('heading', { name: "Vous n'avez pas encore de vitrine" }),
    ).toBeVisible();
    expect(screen.getByRole('link', { name: 'Créer ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine/nouvelle',
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it('propose de réessayer après une erreur serveur', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () => {
        calls++;
        return calls < 2
          ? HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 })
          : HttpResponse.json(exampleShop);
      }),
    );
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
  });

  it("indique quand le compte n'est pas professionnel (403)", async () => {
    server.use(mine(apiError('permission_denied', 'Refusé.'), 403));
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByRole('alert')).toHaveTextContent('professionnel');
  });
});

describe('lien vers la vitrine publique', () => {
  const name = 'Vue publique';

  it('proposé quand la vitrine est active', async () => {
    server.use(
      ...referentialHandlers,
      http.get(`${API}/api/v1/shops/mine/`, () =>
        HttpResponse.json({ ...exampleShop, status: 'active' }),
      ),
    );
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByRole('link', { name })).toHaveAttribute('href', '/shops/7');
  });

  it('absent tant que le public ne peut pas la voir', async () => {
    server.use(
      ...referentialHandlers,
      http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)),
    );
    renderApp('/vitrine', { withSession: true });
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(screen.queryByRole('link', { name })).not.toBeInTheDocument();
  });
});

describe('Ma vitrine hors ligne', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });

  it('sans données : dit qu’il faut le réseau, sans squelette sans fin', async () => {
    server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.error()));
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    renderApp('/vitrine', { withSession: true });
    expect(
      await screen.findByText('Hors ligne. Cet écran a besoin du réseau.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('status', { name: /^Chargement/ })).not.toBeInTheDocument();
  });
});
