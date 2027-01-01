import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import '../../i18n';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import { BRAND_NAME } from '../../config/brand';
import { memoryStorage, renderApp } from '../../test/render';
import { delay, http, HttpResponse } from 'msw';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';
import { AppShell } from './AppShell';

// Modules différés chargés d'avance : React les obtient aussitôt, au lieu de les recevoir après la
// fin du test qui les a demandés (avertissement act(...) dans le test suivant).
beforeAll(() =>
  Promise.all([
    import('../../demo/DemoFooter'),
    import('../../demo/HomeDemo'),
    import('../../demo/CardsDemo'),
    import('../../demo/DemoShopPage'),
    import('../../features/home/HomePage'),
    import('../../features/loyalty/CardsPage'),
    import('../../features/shop/VitrinesPage'),
    import('../../features/auth/LoginPage'),
  ]),
);

beforeEach(() => server.use(...referentialHandlers));
afterEach(() => Reflect.deleteProperty(window, 'matchMedia'));

const nav = () => screen.getByRole('navigation', { name: 'Navigation principale' });
const link = (name: string) => within(nav()).getByRole('link', { name });
const names = () =>
  within(nav())
    .getAllByRole('link')
    .map((l) => l.textContent);
const header = () => screen.getByRole('banner');
const headerBand = () => header().querySelector('svg pattern');
const patterns = () => document.querySelectorAll('svg pattern');
const FOOTER = 'Données de démonstration · Prix, notes et numéros sont fictifs.';

/** Ordinateur : la navigation passe dans l'en-tête. */
function wide() {
  window.matchMedia = vi.fn((query: string) => ({
    matches: query === '(min-width: 768px)',
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia;
}

/** La coquille telle que la version de production la construit. */
function production(path = '/', withSession = false) {
  const services = createServices({ baseUrl: API, storage: memoryStorage(), timeoutMs: 2000 });
  if (withSession) services.tokens.set({ access: 'a', refresh: 'r' });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders services={services}>
        <Routes>
          <Route element={<AppShell demo={null} />}>
            <Route path="*" element={<main>page</main>} />
          </Route>
        </Routes>
      </AppProviders>
    </MemoryRouter>,
  );
}

describe('coquille sur téléphone', () => {
  it('en-tête de marque avec son losange, profil, thème, et trois destinations en bas', async () => {
    const { container } = renderApp('/');
    const brand = within(header()).getByRole('link', { name: BRAND_NAME });
    expect(brand.querySelector('svg[aria-hidden="true"]')).not.toBeNull();
    expect(within(header()).getByRole('link', { name: 'Profil' })).toHaveAttribute(
      'href',
      '/profil',
    );
    expect(within(header()).getByRole('button', { name: 'Sombre' })).toBeInTheDocument();
    expect(header()).not.toContainElement(nav());
    expect(names()).toEqual(['Accueil', 'Mes cartes', 'Vitrine']);
    for (const item of within(nav()).getAllByRole('link'))
      expect(item.querySelector('svg')).not.toBeNull();
    expect(link('Accueil')).toHaveAttribute('aria-current', 'page');
    // Accueil et pied de page sont chargés à la demande : attendus avant l'analyse.
    await screen.findByText(FOOTER);
    await screen.findAllByRole('article');
    await screen.findByRole('button', { name: /^Couture/ });
    await waitFor(() => expect(screen.queryByRole('status', { name: /^Chargement/ })).toBeNull());
    expect(await axe(container)).toHaveNoViolations();
  });

  it('un lien permet de sauter l’en-tête', async () => {
    renderApp('/');
    const skip = screen.getByRole('link', { name: 'Aller au contenu' });
    expect(skip).toHaveAttribute('href', '#contenu');
    expect(document.getElementById('contenu')).toContainElement(await screen.findByRole('main'));
  });

  it('la bande de motif est sur l’accueil, et là seulement', async () => {
    renderApp('/');
    await screen.findByRole('heading', { level: 1 });
    expect(headerBand()).not.toBeNull();
    await userEvent.click(link('Mes cartes'));
    await screen.findByRole('heading', { level: 1, name: /^Mes cartes/ });
    expect(headerBand()).toBeNull();
    await userEvent.click(link('Accueil'));
    await waitFor(() => expect(headerBand()).not.toBeNull());
    // Les exemples de l'accueil sont chargés à la demande : pas après la fin de ce test.
    await screen.findAllByRole('article');
  });

  it('/recherche : « Bientôt disponible », un seul motif, pas d’entrée de navigation', async () => {
    const { container } = renderApp('/recherche');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'La recherche arrive bientôt' }),
    ).toBeInTheDocument();
    await screen.findByText(FOOTER);
    expect(patterns()).toHaveLength(1);
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each([['/annonces/demo-1', 'Le détail des annonces arrive bientôt']])(
    '%s : « bientôt », pas une erreur',
    async (path, title) => {
      renderApp(path);
      expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    },
  );

  it('une adresse inconnue mène à l’accueil', async () => {
    renderApp('/nimporte-quoi');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/));
  });

  it('bandeau « Hors ligne » sur tous les écrans', async () => {
    renderApp('/cartes');
    await screen.findByRole('heading', { level: 1 });
    expect(screen.queryByText(/^Hors ligne\. Certaines/)).not.toBeInTheDocument();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    expect(await screen.findByText(/^Hors ligne\. Certaines/)).toBeInTheDocument();
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
    await waitFor(() =>
      expect(screen.queryByText(/^Hors ligne\. Certaines/)).not.toBeInTheDocument(),
    );
  });
});

describe('coquille sur ordinateur', () => {
  it('une seule navigation, dans l’en-tête, avec « Composants » en démonstration', async () => {
    wide();
    const { container } = renderApp('/cartes');
    await screen.findByRole('heading', { level: 1 });
    // Les cartes d'exemple, leurs QR codes et le pied de page sont chargés à la demande.
    await screen.findByText(FOOTER);
    await waitFor(() => expect(screen.queryByRole('status', { name: /^Chargement/ })).toBeNull());
    await screen.findAllByRole('img', { name: /QR code/ });
    expect(header()).toContainElement(nav());
    expect(names()).toEqual(['Accueil', 'Mes cartes', 'Vitrine', 'Composants']);
    expect(link('Mes cartes')).toHaveAttribute('aria-current', 'page');
    expect(link('Composants')).toHaveAttribute('href', '/style');
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('démonstration et production', () => {
  it('démonstration : pied de page qui dit que tout est fictif', async () => {
    renderApp('/');
    expect(await screen.findByText(FOOTER)).toBeInTheDocument();
  });

  it('production : ni « Composants » ni pied de page de démonstration', () => {
    wide();
    production();
    expect(names()).toEqual(['Accueil', 'Mes cartes', 'Vitrine']);
    expect(screen.queryByText(/démonstration/i)).not.toBeInTheDocument();
    // Le pied de page public (FE-043) ne porte que les liens vers les textes.
    expect(screen.getByRole('contentinfo')).toHaveTextContent(
      /^Conditions d’utilisationConfidentialité$/,
    );
  });
});

describe('entrée « Vitrine » : jamais d’impasse', () => {
  it('démonstration : la vitrine d’exemple', () => {
    renderApp('/');
    expect(link('Vitrine')).toHaveAttribute('href', '/shops/demo-aissatou');
  });

  it('production, visiteur : une page publique qui explique, sans connexion forcée', () => {
    production();
    expect(link('Vitrine')).toHaveAttribute('href', '/vitrines');
  });

  const asRole = (role: string) =>
    server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })));

  it('professionnel, rôle lu : l’entrée mène à « Ma vitrine »', async () => {
    asRole('pro');
    renderApp('/profil', { withSession: true });
    await waitFor(() => expect(link('Vitrine')).toHaveAttribute('href', '/vitrine'));
    await screen.findByText(FOOTER);
  });

  it.each(['client', 'ambassador'])('démonstration, %s : la vitrine d’exemple', async (role) => {
    asRole(role);
    renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    expect(link('Vitrine')).toHaveAttribute('href', '/shops/demo-aissatou');
    await screen.findByText(FOOTER);
  });

  it('rôle pas encore lu : les vitrines, et la coquille ne le demande pas d’elle-même', async () => {
    let reads = 0;
    server.use(
      http.get(`${API}/api/v1/me/`, () => {
        reads++;
        return HttpResponse.json(exampleProfile);
      }),
    );
    // La consultation d'une page publique n'envoie rien de la session.
    renderApp('/shops/demo-mamadou', { withSession: true });
    await screen.findByRole('heading', { level: 1, name: 'Mamadou Barry' });
    await screen.findByText(FOOTER);
    expect(link('Vitrine')).toHaveAttribute('href', '/vitrines');
    expect(reads).toBe(0);
  });

  it('rôle illisible : la page publique, sans impasse, qui mène encore à « Ma vitrine »', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    renderApp('/vitrines', { withSession: true });
    expect(await screen.findByRole('link', { name: 'Ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    expect(link('Vitrine')).toHaveAttribute('href', '/vitrines');
    await screen.findByText(FOOTER);
  });

  it('client connecté : la page des vitrines s’ouvre, sans redirection ni invite à se connecter', async () => {
    asRole('client');
    renderApp('/vitrines', { withSession: true });
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Vitrines des artisans' }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('link', { name: 'Ma vitrine' })).not.toBeInTheDocument(),
    );
    await screen.findByText(FOOTER);
    expect(screen.queryByRole('link', { name: 'Se connecter' })).not.toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrines$/);
    expect(link('Vitrine')).toHaveAttribute('aria-current', 'page');
  });

  it('session, rôle en cours de lecture : un squelette, pas la page publique', async () => {
    server.use(http.get(`${API}/api/v1/me/`, () => delay('infinite')));
    renderApp('/vitrines', { withSession: true });
    expect(await screen.findByRole('status', { name: /^Chargement/ })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument();
    await screen.findByText(FOOTER);
  });

  it('lecture du rôle trop lente : la page, avec « Ma vitrine », sans attendre sans fin', async () => {
    server.use(http.get(`${API}/api/v1/me/`, () => delay('infinite')));
    renderApp('/vitrines', { withSession: true });
    expect(
      await screen.findByRole('link', { name: 'Ma vitrine' }, { timeout: 5000 }),
    ).toBeInTheDocument();
  }, 10_000);

  it('hors ligne avec une session : la page tout de suite', async () => {
    act(() => void window.dispatchEvent(new Event('offline')));
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    renderApp('/vitrines', { withSession: true });
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Vitrines des artisans' }),
    ).toBeInTheDocument();
    await screen.findByText(FOOTER);
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });

  it('« Ma vitrine » remplace la page : un seul « Retour » suffit', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    renderApp('/vitrines', { withSession: true });
    const mine = await screen.findByRole('link', { name: 'Ma vitrine' });
    await screen.findByText(FOOTER);
    // `replace` ne se lit pas dans le DOM : l'historique est vérifié dans e2e/session.spec.ts.
    await userEvent.click(mine);
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  });

  it('la vitrine d’un autre commerçant n’allume pas « Vitrine »', async () => {
    renderApp('/shops/demo-mamadou');
    await screen.findByRole('heading', { level: 1, name: 'Mamadou Barry' });
    await screen.findByText(FOOTER);
    expect(link('Vitrine')).not.toHaveAttribute('aria-current');
  });

  it('la page publique dit comment voir une vitrine, et où gérer la sienne', async () => {
    const { container } = renderApp('/vitrines');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Vitrines des artisans' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/son lien ou son QR code/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toHaveAttribute('href', '/');
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.click(screen.getByRole('link', { name: 'Se connecter' }));
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('professionnel connecté, la page publique mène directement à « Ma vitrine »', async () => {
    asRole('pro');
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () =>
        HttpResponse.json(apiError('not_found', 'x'), { status: 404 }),
      ),
    );
    renderApp('/vitrines', { withSession: true });
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  });
});

describe('profil, depuis l’en-tête', () => {
  const profile = () => within(header()).getByRole('link', { name: 'Profil' });

  it('sans session : connexion', async () => {
    renderApp('/');
    await userEvent.click(profile());
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('les pages de gestion de la vitrine sont rangées sous « Vitrine »', async () => {
    renderApp('/vitrine/photos', { withSession: true });
    expect(link('Vitrine')).toHaveAttribute('aria-current', 'page');
  });

  it('déconnexion, puis « Profil » : la connexion est de nouveau proposée', async () => {
    const user = userEvent.setup();
    renderApp('/profil', { withSession: true });
    await user.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/));
    await user.click(profile());
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });
});
