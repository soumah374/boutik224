/** Les réalisations de l'API sur la vitrine publique et sur « Ma vitrine » (FE-021). */
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const REALIZATIONS = `${API}/api/v1/shops/7/realizations/`;
const image = (id: number, width: number, real = width) => ({
  url: `https://media.example/media/${id}/${width}.webp`,
  width: real,
  height: (real * 3) / 4,
});
const work = (id: number, caption = '') => ({
  id,
  caption,
  position: id - 1,
  images: { 200: image(id, 200), 600: image(id, 600), 1200: image(id, 1200, 900) },
});
const page = (results: unknown) => ({ next: null, previous: null, results });
const serve = (results: unknown) =>
  server.use(http.get(REALIZATIONS, () => HttpResponse.json(page(results))));

const active = { ...exampleShop, status: 'active' };
const section = () => screen.findByRole('region', { name: 'Réalisations' });
const noSection = () => screen.queryByRole('region', { name: 'Réalisations' });
const title = () => screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
/** La demande des réalisations est finie : son squelette n'est plus là. */
const settled = () =>
  waitFor(() =>
    expect(
      screen.queryByRole('status', { name: 'Chargement des réalisations' }),
    ).not.toBeInTheDocument(),
  );

beforeEach(() =>
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/shops/7/`, () => HttpResponse.json(active)),
  ),
);
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

describe('réalisations sur la vitrine publique', () => {
  it('les photos dans l’ordre de l’API, avec leur légende, sans exemple à côté', async () => {
    serve([work(1, 'Robe de mariée en bazin'), work(2)]);
    const { container } = renderApp('/shops/7');
    const items = within(await section()).getAllByRole('listitem');
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent('Robe de mariée en bazin');
    expect(items[1]).toHaveTextContent(/^$/);
    // Le nom de l'image ne répète pas la légende, lue juste après.
    const photo = within(items[0]!).getByRole('img', { name: 'Réalisation 1' });
    expect(photo).toHaveAttribute('loading', 'lazy');
    expect(photo).toHaveAttribute('src', image(1, 600).url);
    // Largeur réelle : une petite photo n'est jamais agrandie par le serveur.
    expect(photo).toHaveAttribute(
      'srcset',
      [`${image(1, 200).url} 200w`, `${image(1, 600).url} 600w`, `${image(1, 1200).url} 900w`].join(
        ', ',
      ),
    );
    await screen.findByRole('heading', { name: 'Avis de démonstration' });
    expect(screen.queryByText(/Emplacement photo/)).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('se lisent comme un visiteur : la session n’est ni envoyée ni renouvelée', async () => {
    const seen: (string | null)[] = [];
    let refreshes = 0;
    server.use(
      http.get(REALIZATIONS, ({ request }) => {
        seen.push(request.headers.get('Authorization'));
        return HttpResponse.json(page([work(1, 'Boubou')]));
      }),
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        refreshes++;
        return HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 });
      }),
    );
    const storage = memoryStorage({ 'boutik224.refresh': 'refresh-perime' });
    const { services } = renderApp('/shops/7', { storage });
    await screen.findByText('Boubou');
    expect(seen).toEqual([null]);
    expect(refreshes).toBe(0);
    expect(services.tokens.getRefresh()).toBe('refresh-perime');
  });

  it('aucune réalisation : aucune section', async () => {
    serve([]);
    renderApp('/shops/7');
    await title();
    await settled();
    expect(noSection()).not.toBeInTheDocument();
  });

  it('une photo illisible laisse le pictogramme du métier à sa place', async () => {
    serve([work(1, 'Boubou')]);
    renderApp('/shops/7');
    const region = await section();
    fireEvent.error(within(region).getByRole('img'));
    expect(within(region).queryByRole('img')).not.toBeInTheDocument();
    expect(region.querySelector('.lucide-scissors')).not.toBeNull();
    expect(region).toHaveTextContent('Boubou');
  });

  it('éléments inexploitables ignorés, 30 photos au plus', async () => {
    const bad = { ...image(1, 600), url: 'javascript:alert(1)' };
    serve([
      null,
      { ...work(98), images: { 200: bad, 600: bad, 1200: bad } },
      { ...work(99), images: null },
      ...Array.from({ length: 35 }, (_, i) => work(i + 1)),
    ]);
    renderApp('/shops/7');
    const items = within(await section()).getAllByRole('listitem');
    expect(items).toHaveLength(30);
    expect(within(items[0]!).getByRole('img')).toHaveAttribute('src', image(1, 600).url);
  });

  it('téléphone ancien, sans `URL.canParse` : les photos s’affichent', async () => {
    const native = Object.getOwnPropertyDescriptor(URL, 'canParse');
    Object.defineProperty(URL, 'canParse', { configurable: true, value: undefined });
    try {
      serve([
        { ...work(9), images: { 200: { ...image(9, 200), url: 'pas une adresse' } } },
        work(1, 'Boubou'),
      ]);
      renderApp('/shops/7');
      const region = await section();
      expect(within(region).queryByRole('alert')).not.toBeInTheDocument();
      expect(within(region).getAllByRole('listitem')).toHaveLength(1);
    } finally {
      if (native) Object.defineProperty(URL, 'canParse', native);
      else Reflect.deleteProperty(URL, 'canParse');
    }
  });

  it('légende bornée à 200 caractères, sans couper un émoji', async () => {
    serve([work(1, '🧵'.repeat(250))]);
    renderApp('/shops/7');
    const item = within(await section()).getByRole('listitem');
    expect(item.textContent).toBe('🧵'.repeat(200));
  });

  it('panne : le reste de la fiche tient, et on peut réessayer', async () => {
    let calls = 0;
    server.use(
      http.get(REALIZATIONS, () =>
        ++calls === 1
          ? HttpResponse.json(apiError('validation_error', 'x'), { status: 400 })
          : HttpResponse.json(page([work(1, 'Boubou')])),
      ),
    );
    renderApp('/shops/7');
    await title();
    const region = await section();
    expect(within(region).getByRole('alert')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Appeler' })).toBeInTheDocument();
    await userEvent.click(within(region).getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByText('Boubou')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('réponse illisible : une erreur, pas une galerie vide', async () => {
    serve('oups');
    renderApp('/shops/7');
    expect(within(await section()).getByRole('alert')).toBeInTheDocument();
  });

  it('vitrine retirée entre-temps (404) : aucune section, aucune erreur', async () => {
    server.use(
      http.get(REALIZATIONS, () => HttpResponse.json(apiError('not_found', 'x'), { status: 404 })),
    );
    renderApp('/shops/7');
    await title();
    await settled();
    expect(noSection()).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('hors ligne : le dit, sans squelette sans fin ni photo gardée sur le téléphone', async () => {
    serve([work(1, 'Boubou')]);
    const storage = memoryStorage();
    const first = renderApp('/shops/7', { storage });
    await screen.findByText('Boubou');
    expect(JSON.stringify(storage.getItem('boutik224.shops'))).not.toMatch(/media\.example|Boubou/);
    first.unmount();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    renderApp('/shops/7', { storage });
    expect(await section()).toHaveTextContent('Les réalisations s’affichent avec le réseau.');
    await settled();
  });
});

describe('réalisations sur « Ma vitrine »', () => {
  const mine = (status: string) =>
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
      http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json({ ...exampleShop, status })),
    );

  it('le propriétaire voit les siennes, même avant la publication', async () => {
    mine('phone_verified');
    let auth: string | null = null;
    server.use(
      http.get(REALIZATIONS, ({ request }) => {
        auth = request.headers.get('Authorization');
        return HttpResponse.json(page([work(1, 'Boubou')]));
      }),
    );
    renderApp('/vitrine', { withSession: true });
    expect(await section()).toHaveTextContent('Boubou');
    expect(auth).toBe('Bearer access-1');
  });

  it('« Vue publique » relit en visiteur, sans reprendre la réponse du propriétaire', async () => {
    mine('active');
    const seen: (string | null)[] = [];
    server.use(
      http.get(REALIZATIONS, ({ request }) => {
        const auth = request.headers.get('Authorization');
        seen.push(auth);
        return HttpResponse.json(page([work(1, auth ? 'Côté atelier' : 'Côté public')]));
      }),
    );
    renderApp('/vitrine', { withSession: true });
    await screen.findByText('Côté atelier');
    await userEvent.click(screen.getByRole('link', { name: 'Vue publique' }));
    expect(await screen.findByText('Côté public')).toBeInTheDocument();
    expect(seen).toEqual(['Bearer access-1', null]);
  });

  it('une relecture en échec garde les photos déjà affichées', async () => {
    mine('active');
    serve([work(1, 'Boubou')]);
    const { back } = renderApp('/vitrine', { withSession: true });
    await screen.findByText('Boubou');
    await userEvent.click(screen.getByRole('link', { name: 'Modifier ma vitrine' }));
    await screen.findByLabelText('Nom de la vitrine');
    let failed = 0;
    server.use(
      http.get(REALIZATIONS, () => {
        failed++;
        return HttpResponse.json(apiError('validation_error', 'x'), { status: 400 });
      }),
    );
    // La réponse gardée en mémoire est périmée : elle est redemandée au retour.
    const later = Date.now() + 60_000;
    vi.spyOn(Date, 'now').mockReturnValue(later);
    await back();
    await waitFor(() => expect(failed).toBe(1));
    await act(() => delay(50));
    expect(screen.getByText('Boubou')).toBeInTheDocument();
    expect(within(await section()).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('le propriétaire peut les gérer d’ici', async () => {
    mine('active');
    serve([work(1, 'Boubou')]);
    renderApp('/vitrine', { withSession: true });
    await section();
    expect(screen.getByRole('link', { name: 'Gérer mes réalisations' })).toHaveAttribute(
      'href',
      '/vitrine/realisations',
    );
  });
});
