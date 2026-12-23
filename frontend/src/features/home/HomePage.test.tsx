import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import { exampleCommunes, exampleTrades, referentialHandlers } from '../../test/shopMocks';
import HomePage from './HomePage';

const COMMUNES = `${API}/api/v1/ref/communes/`;
const TRADES = `${API}/api/v1/ref/trades/`;

type Position = { coords: { latitude: number; longitude: number; accuracy: number } };
function stubGeolocation(
  answer: (ok: (p: Position) => void, ko: (e: { code: number }) => void) => void,
) {
  const getCurrentPosition = vi.fn(answer);
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { getCurrentPosition },
  });
  return getCurrentPosition;
}
const at = (latitude: number, longitude: number, accuracy = 30) =>
  stubGeolocation((ok) => ok({ coords: { latitude, longitude, accuracy } }));
/** Position qui n'arrive que quand le test la donne. */
function later() {
  let answer: ((p: Position) => void) | undefined;
  const geo = stubGeolocation((ok) => void (answer = ok));
  const give = () =>
    act(() => answer!({ coords: { latitude: 9.5049, longitude: -13.7151, accuracy: 30 } }));
  return { geo, give };
}

function goOffline() {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
  act(() => void window.dispatchEvent(new Event('offline')));
}
function goOnline() {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
}

const commune = () => screen.findByRole('combobox', { name: 'Commune' });
const nearMe = () => screen.findByRole('button', { name: 'Près de chez moi' });

/** L'accueil tel que la version de production le construit : sans module de démonstration. */
function renderProduction(storage = memoryStorage()) {
  const services = createServices({ baseUrl: API, storage, timeoutMs: 2000 });
  return render(
    <MemoryRouter>
      <AppProviders services={services}>
        <HomePage demo={null} />
      </AppProviders>
    </MemoryRouter>,
  );
}

beforeEach(() => server.use(...referentialHandlers));
afterEach(() => {
  goOnline();
  Reflect.deleteProperty(navigator, 'geolocation');
});

describe('accueil d’un visiteur sans session', () => {
  it('s’affiche sur « / » sans compte, avec quartiers et métiers de l’API', async () => {
    const { container } = renderApp('/');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Que cherchez-vous ?' }),
    ).toBeInTheDocument();
    const select = await commune();
    expect(within(select).getByRole('option', { name: 'Kaloum' })).toBeInTheDocument();
    const trades = await screen.findByRole('list', { name: 'Métiers' });
    for (const { name } of exampleTrades)
      expect(within(trades).getByText(name)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Connexion' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('demande les référentiels sans jeton, même avec une session', async () => {
    const sent: (string | null)[] = [];
    server.use(
      http.get(TRADES, ({ request }) => {
        sent.push(request.headers.get('Authorization'));
        return HttpResponse.json(exampleTrades);
      }),
    );
    renderApp('/', { withSession: true });
    await screen.findByText('Couture et stylisme');
    expect(sent).toEqual([null]);
  });

  it('choisir une commune propose ses quartiers ; changer de commune efface le quartier', async () => {
    const user = userEvent.setup();
    renderProduction();
    const quartier = await screen.findByRole('combobox', { name: 'Quartier' });
    expect(quartier).toBeDisabled();
    await user.selectOptions(await commune(), 'kaloum');
    await user.selectOptions(quartier, 'kaloum-boulbinet');
    expect(screen.getByText(/Quartier choisi : Boulbinet, Kaloum/)).toBeInTheDocument();
    await user.selectOptions(await commune(), 'matam');
    expect(quartier).toHaveValue('');
  });

  it('au clavier : recherche, commune, quartier, puis « Près de chez moi »', async () => {
    const user = userEvent.setup();
    renderApp('/');
    const search = await screen.findByRole('searchbox', { name: 'Chercher' });
    await commune();
    search.focus();
    await user.tab();
    expect(screen.getByRole('button', { name: 'Chercher' })).toHaveFocus();
    await user.tab();
    expect(await commune()).toHaveFocus();
    await user.tab();
    // Sans commune, le quartier est désactivé et sauté.
    expect(await nearMe()).toHaveFocus();
  });

  it('montre huit ou neuf métiers, puis tous à la demande', async () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ code: `m${i}`, name: `Métier ${i}` }));
    server.use(http.get(TRADES, () => HttpResponse.json(many)));
    renderProduction();
    const list = await screen.findByRole('list', { name: 'Métiers' });
    expect(within(list).getAllByRole('listitem')).toHaveLength(9);
    const more = screen.getByRole('button', { name: 'Tous les métiers (12)' });
    expect(more).toHaveAttribute('aria-expanded', 'false');
    await userEvent.click(more);
    expect(within(list).getAllByRole('listitem')).toHaveLength(12);
    expect(screen.getByRole('button', { name: 'Moins de métiers' })).toHaveAttribute(
      'aria-expanded',
      'true',
    );
  });
});

describe('« Près de chez moi »', () => {
  it('ne demande la position qu’après un appui, puis choisit le quartier le plus proche', async () => {
    const geo = at(9.5049, -13.7151);
    renderProduction();
    const button = await nearMe();
    expect(geo).not.toHaveBeenCalled();
    await userEvent.click(button);
    expect(geo).toHaveBeenCalledTimes(1);
    expect(await commune()).toHaveValue('kaloum');
    expect(screen.getByRole('combobox', { name: 'Quartier' })).toHaveValue('kaloum-boulbinet');
    expect(screen.getByText(/Quartier le plus proche : Boulbinet, Kaloum/)).toBeInTheDocument();
  });

  it('n’envoie la position à aucun serveur et ne la conserve pas', async () => {
    at(9.5049, -13.7151);
    const urls: string[] = [];
    const listener = ({ request }: { request: Request }) => void urls.push(request.url);
    server.events.on('request:start', listener);
    const storage = memoryStorage();
    renderProduction(storage);
    await userEvent.click(await nearMe());
    await screen.findByText(/Quartier le plus proche/);
    server.events.removeListener('request:start', listener);
    expect(urls.join(' ')).not.toMatch(/9\.50|13\.71/);
    const stored = Array.from({ length: storage.length }, (_, i) =>
      storage.getItem(storage.key(i)!),
    ).join(' ');
    expect(stored).not.toMatch(/9\.5049|13\.7151/);
  });

  it('refus : message, et la liste reste utilisable', async () => {
    stubGeolocation((_ok, ko) => ko({ code: 1 }));
    renderProduction();
    await userEvent.click(await nearMe());
    expect(
      await screen.findByText('Position refusée. Choisissez votre quartier dans la liste.'),
    ).toBeInTheDocument();
    expect(await commune()).toBeEnabled();
    expect(await nearMe()).not.toHaveAttribute('aria-busy');
  });

  it.each([
    ['position introuvable', () => stubGeolocation((_ok, ko) => ko({ code: 2 })), /introuvable/],
    ['téléphone sans géolocalisation', () => undefined, /ne donne pas la position/],
    ['loin de Conakry', () => at(10.38, -9.31), /loin des quartiers/],
  ])('%s', async (_name, arrange, message) => {
    arrange();
    renderProduction();
    await userEvent.click(await nearMe());
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(await commune()).toHaveValue('');
  });

  it('montre qu’elle cherche, sans second appel', async () => {
    const geo = stubGeolocation(() => undefined);
    renderProduction();
    await userEvent.click(await nearMe());
    const button = screen.getByRole('button', { name: 'Recherche de votre position…' });
    expect(button).toHaveAttribute('aria-busy', 'true');
    await userEvent.click(button);
    expect(geo).toHaveBeenCalledTimes(1);
  });
});

describe.each([
  ['quartiers', COMMUNES, 'Chargement des quartiers', 'Aucun quartier disponible pour le moment.'],
  ['métiers', TRADES, 'Chargement des métiers', 'Aucun métier disponible pour le moment.'],
])('zone %s', (zone, url, loading, empty) => {
  it('chargement', async () => {
    server.use(http.get(url, () => new Promise<never>(() => undefined)));
    renderProduction();
    expect(await screen.findByRole('status', { name: loading })).toBeInTheDocument();
  });

  it('vide', async () => {
    server.use(http.get(url, () => HttpResponse.json([])));
    renderProduction();
    expect(await screen.findByText(empty)).toBeInTheDocument();
  });

  it('erreur, puis « Réessayer » recharge', async () => {
    server.use(
      http.get(url, () => HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 })),
    );
    renderProduction();
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    server.resetHandlers();
    server.use(...referentialHandlers);
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });

  it('trop de demandes : le délai est dit', async () => {
    server.use(
      http.get(url, () =>
        HttpResponse.json(apiError('rate_limited', 'x', { retry_after: 30 }), { status: 429 }),
      ),
    );
    renderProduction();
    expect(await screen.findByRole('alert')).toHaveTextContent('Réessayez dans 30 secondes');
  });

  it('hors ligne sans données : message clair, puis chargement au retour du réseau', async () => {
    goOffline();
    server.use(http.get(url, () => HttpResponse.error()));
    renderProduction();
    expect(
      await screen.findByText(`Hors ligne. Les ${zone} s’afficheront au retour du réseau.`),
    ).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    server.resetHandlers();
    server.use(...referentialHandlers);
    goOnline();
    await waitFor(() =>
      expect(screen.queryByText(/s’afficheront au retour/)).not.toBeInTheDocument(),
    );
    expect(await screen.findByRole('combobox', { name: 'Commune' })).toBeInTheDocument();
  });
});

describe('référentiels hors ligne', () => {
  it('garde les dernières données, et elles seules, pour la visite suivante', async () => {
    const storage = memoryStorage();
    const first = renderProduction(storage);
    await screen.findByText('Couture et stylisme');
    await commune();
    first.unmount();

    goOffline();
    server.use(
      http.get(COMMUNES, () => HttpResponse.error()),
      http.get(TRADES, () => HttpResponse.error()),
    );
    renderProduction(storage);
    expect(await screen.findByText('Couture et stylisme')).toBeInTheDocument();
    expect(within(await commune()).getByRole('option', { name: 'Matam' })).toBeInTheDocument();
    const keys = Array.from({ length: storage.length }, (_, i) => storage.key(i)!);
    expect(keys.sort()).toEqual(['boutik224.ref.communes', 'boutik224.ref.trades']);
  });

  it('une erreur de rafraîchissement ne cache pas les données gardées', async () => {
    const storage = memoryStorage({
      'boutik224.ref.trades': JSON.stringify({ at: 0, data: exampleTrades }),
      'boutik224.ref.communes': JSON.stringify({ at: 0, data: exampleCommunes }),
    });
    let calls = 0;
    server.use(
      http.get(TRADES, () => {
        calls++;
        return HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 });
      }),
    );
    renderProduction(storage);
    await waitFor(() => expect(calls).toBe(1));
    expect(screen.getByText('Couture et stylisme')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each(['pas du JSON', '{"at":1,"data":{}}', '{"at":1,"data":[null]}'])(
    'ignore une donnée gardée illisible : %s',
    async (stored) => {
      renderProduction(memoryStorage({ 'boutik224.ref.trades': stored }));
      expect(await screen.findByText('Couture et stylisme')).toBeInTheDocument();
    },
  );
});

describe('production : ni démonstration ni bouton sans suite', () => {
  it('un seul « bientôt », dans la section des métiers, sans faux champ ni section vide', async () => {
    const { container } = renderProduction();
    await screen.findByText('Couture et stylisme');
    expect(
      screen.getByRole('heading', { level: 1, name: 'Artisans et commerces de Conakry' }),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/bientôt/i)).toHaveLength(1);
    expect(screen.getByRole('region', { name: 'Métiers' })).toHaveTextContent(
      'La recherche par métier et les annonces arrivent bientôt.',
    );
    expect(screen.queryByRole('heading', { name: 'Annonces récentes' })).not.toBeInTheDocument();
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
    expect(screen.queryByText(/démonstration/i)).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/GNF/);
    // Les métiers se lisent mais ne se touchent pas : une liste, pas des cartes-boutons.
    const trades = screen.getByRole('list', { name: 'Métiers' });
    expect(within(trades).queryByRole('button')).not.toBeInTheDocument();
    expect(trades).toHaveAttribute('data-clickable', 'false');
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('production : ce qu’on peut vraiment faire', () => {
  const many = Array.from({ length: 20 }, (_, i) => ({ code: `m${i}`, name: `Métier ${i}` }));
  afterEach(() => Reflect.deleteProperty(window, 'matchMedia'));

  it('les métiers d’abord, puis le quartier ; aucun bouton principal ni parcours sans issue', async () => {
    renderProduction();
    const button = await nearMe();
    expect(button).toHaveAttribute('data-variant', 'secondary');
    expect(document.querySelector('[data-primary], [data-variant="primary"]')).toBeNull();
    expect(screen.queryByRole('link', { name: 'Créer ma vitrine' })).not.toBeInTheDocument();
    expect(screen.queryByText(/Commerçant ou artisan/)).not.toBeInTheDocument();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    expect(
      screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent),
    ).toEqual(['Métiers', 'Votre quartier']);
  });

  it('démonstration : « Près de chez moi » reste l’action principale', async () => {
    renderApp('/');
    expect(await nearMe()).toHaveAttribute('data-variant', 'primary');
  });

  it('grand écran : tous les métiers sont là, sans bouton pour les déplier', async () => {
    window.matchMedia = vi.fn((query: string) => ({
      matches: query === '(min-width: 1024px)',
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    })) as unknown as typeof window.matchMedia;
    server.use(http.get(TRADES, () => HttpResponse.json(many)));
    renderProduction();
    const list = await screen.findByRole('list', { name: 'Métiers' });
    expect(within(list).getAllByRole('listitem')).toHaveLength(20);
    expect(screen.queryByRole('button', { name: /métiers/i })).not.toBeInTheDocument();
  });

  it('choisir un quartier n’ajoute pas d’étape à l’historique', async () => {
    const services = createServices({ baseUrl: API, storage: memoryStorage(), timeoutMs: 2000 });
    function Back() {
      const navigate = useNavigate();
      const { pathname } = useLocation();
      return (
        <>
          <button onClick={() => navigate(-1)}>retour</button>
          <output data-testid="path">{pathname}</output>
        </>
      );
    }
    render(
      <MemoryRouter initialEntries={['/avant', '/']} initialIndex={1}>
        <AppProviders services={services}>
          <Back />
          <HomePage demo={null} />
        </AppProviders>
      </MemoryRouter>,
    );
    await userEvent.selectOptions(await commune(), 'kaloum');
    await userEvent.click(screen.getByRole('button', { name: 'retour' }));
    expect(screen.getByTestId('path')).toHaveTextContent('/avant');
  });
});

describe('« Près de chez moi » : précision et choix faits pendant l’attente', () => {
  it.each([20_000, 2001, Number.NaN])(
    'précision de %s m : aucun quartier affirmé, choix manuel proposé',
    async (accuracy) => {
      at(9.5049, -13.7151, accuracy);
      renderProduction();
      await userEvent.click(await nearMe());
      expect(await screen.findByText(/Position trop imprécise/)).toBeInTheDocument();
      expect(screen.queryByText(/Quartier le plus proche/)).not.toBeInTheDocument();
      expect(await commune()).toHaveValue('');
      expect(await commune()).toBeEnabled();
    },
  );

  it('à 2 000 m, le quartier est encore proposé', async () => {
    at(9.5049, -13.7151, 2000);
    renderProduction();
    await userEvent.click(await nearMe());
    expect(await screen.findByText(/Quartier le plus proche/)).toBeInTheDocument();
  });

  it('une réponse tardive ne remplace pas une commune choisie à la main', async () => {
    const { give } = later();
    renderProduction();
    await userEvent.click(await nearMe());
    await userEvent.selectOptions(await commune(), 'matam');
    give();
    expect(await commune()).toHaveValue('matam');
    expect(screen.queryByText(/Quartier le plus proche/)).not.toBeInTheDocument();
    expect(await nearMe()).not.toHaveAttribute('aria-busy');
  });

  it('une réponse tardive garde la recherche saisie entre-temps', async () => {
    const user = userEvent.setup();
    const { give } = later();
    renderApp('/');
    await user.click(await nearMe());
    await user.type(await screen.findByRole('searchbox'), 'boubou{Enter}');
    give();
    expect(await commune()).toHaveValue('kaloum');
    expect(screen.getByTestId('location')).toHaveTextContent('q=boubou');
  });

  it('page quittée avant la réponse : l’adresse du nouvel écran reste intacte', async () => {
    const { give } = later();
    renderApp('/');
    await userEvent.click(await nearMe());
    await userEvent.click(screen.getByRole('link', { name: 'Mes cartes' }));
    await screen.findByRole('heading', { name: 'Mes cartes' });
    give();
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
  });

  it('la demande de position est bornée à 10 secondes', async () => {
    const geo = stubGeolocation(() => undefined);
    renderProduction();
    await userEvent.click(await nearMe());
    expect(geo).toHaveBeenCalledWith(
      expect.any(Function),
      expect.any(Function),
      expect.objectContaining({ timeout: 10_000 }),
    );
  });

  it('un choix à la main remplace le message « le plus proche »', async () => {
    at(9.5049, -13.7151);
    renderProduction();
    await userEvent.click(await nearMe());
    await screen.findByText(/Quartier le plus proche/);
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Quartier' }),
      'kaloum-almamya',
    );
    expect(screen.queryByText(/Quartier le plus proche/)).not.toBeInTheDocument();
    expect(screen.getByText(/Quartier choisi : Almamya, Kaloum/)).toBeInTheDocument();
  });
});

describe('copie gardée des référentiels', () => {
  const stored = (at: number, data: unknown) =>
    memoryStorage({ 'boutik224.ref.communes': JSON.stringify({ at, data }) });

  it('datée du futur (horloge corrigée depuis) : la liste est redemandée', async () => {
    const old = [{ code: 'ancienne', name: 'Ancienne', centroid: null, quartiers: [] }];
    renderProduction(stored(Date.now() + 86_400_000, old));
    expect(await screen.findByRole('option', { name: 'Kaloum' })).toBeInTheDocument();
  });

  it('centre au mauvais type : la copie est ignorée', async () => {
    server.use(http.get(COMMUNES, () => new Promise<never>(() => undefined)));
    const bad = [{ code: 'a', name: 'A', centroid: { lat: '9.5', lng: -13 }, quartiers: [] }];
    renderProduction(stored(Date.now(), bad));
    expect(
      await screen.findByRole('status', { name: 'Chargement des quartiers' }),
    ).toBeInTheDocument();
  });
});

describe('démonstration', () => {
  it('commune inconnue dans l’adresse : toute la ville, comme l’affiche la liste', async () => {
    renderApp('/?commune=nimporte');
    await waitFor(() => expect(screen.getAllByRole('article')).toHaveLength(4));
    expect(await commune()).toHaveValue('');
  });

  it('le quartier choisi filtre aussi les annonces', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await user.selectOptions(await commune(), 'matam');
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Quartier' }),
      'matam-hamdallaye',
    );
    expect(await screen.findByText('Aucune annonce ici')).toBeInTheDocument();
  });

  it('un métier choisi au-delà des neuf premiers reste visible', async () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ code: `m${i}`, name: `Métier ${i}` }));
    server.use(http.get(TRADES, () => HttpResponse.json(many)));
    renderApp('/?metier=m11');
    expect(await screen.findByRole('button', { name: 'Métier 11' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('signale les données, puis filtre par recherche, métier et commune', async () => {
    const user = userEvent.setup();
    const { container } = renderApp('/');
    expect(await screen.findByText('Données de démonstration')).toBeInTheDocument();
    const titles = () =>
      screen.queryAllByRole('article').map((a) => within(a).getByRole('link').textContent);
    await waitFor(() => expect(titles()).toHaveLength(4));
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    expect(titles().length).toBeGreaterThan(4);

    await user.type(screen.getByRole('searchbox', { name: 'Chercher' }), 'boubou{Enter}');
    await waitFor(() => expect(titles()).toEqual(['Boubou brodé sur mesure']));
    await user.clear(screen.getByRole('searchbox', { name: 'Chercher' }));
    await user.click(screen.getByRole('button', { name: 'Chercher' }));
    await waitFor(() => expect(titles().length).toBeGreaterThan(1));

    const coiffure = await screen.findByRole('button', { name: 'Coiffure' });
    await user.click(coiffure);
    expect(coiffure).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() => expect(titles()).toEqual(['Tresses et soins à domicile']));

    await user.selectOptions(await commune(), 'kaloum');
    expect(await screen.findByText('Aucune annonce ici')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Tout afficher' }));
    await waitFor(() => expect(titles().length).toBeGreaterThan(1));
    expect(await axe(container)).toHaveNoViolations();
  });
});
