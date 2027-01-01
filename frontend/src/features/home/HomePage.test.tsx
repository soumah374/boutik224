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

const area = () => screen.findByRole('combobox', { name: 'Votre quartier' });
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
      await screen.findByRole('heading', {
        level: 1,
        name: 'Trouvez les bonnes mains, près de chez vous.',
      }),
    ).toBeInTheDocument();
    expect(screen.getByText('Conakry, Guinée')).toBeInTheDocument();
    const select = await area();
    expect(within(select).getByRole('option', { name: 'Tout Conakry' })).toBeInTheDocument();
    expect(within(select).getByRole('group', { name: 'Kaloum' })).toBeInTheDocument();
    expect(within(select).getByRole('option', { name: 'Boulbinet' })).toBeInTheDocument();
    await screen.findByRole('list', { name: 'Métiers' });
    expect(screen.queryByRole('heading', { name: 'Connexion' })).not.toBeInTheDocument();
    await screen.findByRole('heading', { name: 'Annonces récentes' });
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
    await screen.findByRole('list', { name: 'Métiers' });
    expect(sent).toEqual([null]);
  });

  it('un seul choix : toute la ville, toute une commune ou un quartier', async () => {
    const user = userEvent.setup();
    renderProduction();
    const select = await area();
    await user.selectOptions(select, 'kaloum/kaloum-boulbinet');
    expect(screen.getByText(/Quartier choisi : Boulbinet, Kaloum/)).toBeInTheDocument();
    await user.selectOptions(select, within(select).getByRole('option', { name: 'Tout Matam' }));
    expect(select).toHaveValue('matam');
    expect(screen.queryByText(/Quartier choisi/)).not.toBeInTheDocument();
    await user.selectOptions(select, '');
    expect(select).toHaveValue('');
  });

  it('au clavier : recherche, bouton « Rechercher », quartier', async () => {
    const user = userEvent.setup();
    renderApp('/');
    const search = await screen.findByRole('searchbox', { name: 'Que cherchez-vous ?' });
    await area();
    search.focus();
    await user.tab();
    expect(screen.getByRole('button', { name: 'Rechercher' })).toHaveFocus();
    await user.tab();
    expect(await area()).toHaveFocus();
  });
});

describe('métiers : les six de la maquette, puis tous', () => {
  const referential = [
    ['maconnerie', 'Maçonnerie'],
    ['reparation-telephone', 'Réparation de téléphones'],
    ['couture', 'Couture et stylisme'],
    ['restauration-traiteur', 'Restauration et traiteur'],
    ['mecanique-auto', 'Mécanique automobile'],
    ['electricite-batiment', 'Électricité du bâtiment'],
    ['coiffure', 'Coiffure'],
    ['menuiserie', 'Menuiserie'],
  ].map(([code, name]) => ({ code, name }));
  const shown = (list: HTMLElement) =>
    within(list)
      .getAllByRole('listitem')
      .map((item) => item.textContent);
  const SIX = ['Couture', 'Coiffure', 'Mécanique', 'Électricité', 'Restauration', 'Téléphonie'];

  it.each(['démonstration', 'production'])('%s : noms courts, puis les autres', async (mode) => {
    server.use(http.get(TRADES, () => HttpResponse.json(referential)));
    if (mode === 'production') renderProduction();
    else renderApp('/');
    const list = await screen.findByRole('list', { name: 'Métiers' });
    expect(shown(list)).toEqual(SIX);
    const more = screen.getByRole('button', { name: 'Tous les métiers (8)' });
    expect(more).toHaveAttribute('aria-expanded', 'false');
    await userEvent.click(more);
    expect(shown(list)).toEqual([...SIX, 'Maçonnerie', 'Menuiserie']);
    expect(screen.getByRole('button', { name: 'Moins de métiers' })).toHaveAttribute(
      'aria-expanded',
      'true',
    );
  });

  it('référentiel sans les six : on montre ce qu’il sert, six au plus d’abord', async () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ code: `m${i}`, name: `Métier ${i}` }));
    server.use(http.get(TRADES, () => HttpResponse.json(many)));
    renderProduction();
    const list = await screen.findByRole('list', { name: 'Métiers' });
    expect(within(list).getAllByRole('listitem')).toHaveLength(6);
    expect(screen.getByRole('button', { name: 'Tous les métiers (12)' })).toBeInTheDocument();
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
    expect(await area()).toHaveValue('kaloum/kaloum-boulbinet');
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
    expect(await area()).toBeEnabled();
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
    expect(await area()).toHaveValue('');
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
    expect(await screen.findByRole('combobox', { name: 'Votre quartier' })).toBeInTheDocument();
  });
});

describe('référentiels hors ligne', () => {
  it('garde les dernières données, et elles seules, pour la visite suivante', async () => {
    const storage = memoryStorage();
    const first = renderProduction(storage);
    await screen.findByText('Couture');
    await area();
    first.unmount();

    goOffline();
    server.use(
      http.get(COMMUNES, () => HttpResponse.error()),
      http.get(TRADES, () => HttpResponse.error()),
    );
    renderProduction(storage);
    expect(await screen.findByText('Couture')).toBeInTheDocument();
    expect(within(await area()).getByRole('group', { name: 'Matam' })).toBeInTheDocument();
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
    expect(screen.getByText('Couture')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each(['pas du JSON', '{"at":1,"data":{}}', '{"at":1,"data":[null]}'])(
    'ignore une donnée gardée illisible : %s',
    async (stored) => {
      renderProduction(memoryStorage({ 'boutik224.ref.trades': stored }));
      expect(await screen.findByText('Couture')).toBeInTheDocument();
    },
  );
});

describe('production : ni démonstration ni bouton sans suite', () => {
  it('un seul « bientôt », dans la section des métiers, sans faux champ ni section vide', async () => {
    const { container } = renderProduction();
    await screen.findByRole('list', { name: 'Métiers' });
    expect(
      screen.getByRole('heading', { level: 1, name: 'Artisans et commerces de Conakry' }),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/bientôt/i)).toHaveLength(1);
    expect(screen.getByRole('region', { name: 'Métiers' })).toHaveTextContent(
      'La recherche par métier et les annonces arrivent bientôt.',
    );
    expect(screen.queryByRole('heading', { name: 'Annonces récentes' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /savoir-faire/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Un produit\. Un métier/)).not.toBeInTheDocument();
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
    expect(screen.queryByText(/démonstration/i)).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/GNF|offres/);
    // Les métiers se lisent mais ne se touchent pas : une liste, pas des cartes-boutons.
    const trades = screen.getByRole('list', { name: 'Métiers' });
    expect(within(trades).queryByRole('button')).not.toBeInTheDocument();
    expect(trades).toHaveAttribute('data-clickable', 'false');
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('production : ce qu’on peut vraiment faire', () => {
  it('les métiers d’abord, puis le quartier ; aucun bouton principal ni parcours sans issue', async () => {
    renderProduction();
    const button = await nearMe();
    expect(button).toHaveAttribute('data-variant', 'secondary');
    expect(document.querySelector('[data-primary], [data-variant="primary"]')).toBeNull();
    expect(screen.queryByRole('link', { name: 'Créer ma vitrine' })).not.toBeInTheDocument();
    expect(screen.queryByText(/Commerçant ou artisan/)).not.toBeInTheDocument();
    // Deux liens discrets, vers des écrans qui existent : l'accueil des nouveaux venus (FE-044)
    // et l'aide (FE-042).
    expect(screen.getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual([
      '/bienvenue',
      '/aide',
    ]);
    expect(
      screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent),
    ).toEqual(['Métiers', 'Votre quartier']);
  });

  it('démonstration : « Rechercher » est l’action principale, « Près de chez moi » en contour', async () => {
    renderApp('/');
    expect(await nearMe()).toHaveAttribute('data-variant', 'secondary');
    expect(screen.getByRole('button', { name: 'Rechercher' })).toHaveAttribute(
      'data-variant',
      'primary',
    );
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
    await userEvent.selectOptions(await area(), 'kaloum');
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
      expect(await area()).toHaveValue('');
      expect(await area()).toBeEnabled();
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
    await userEvent.selectOptions(await area(), 'matam');
    give();
    expect(await area()).toHaveValue('matam');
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
    expect(await area()).toHaveValue('kaloum/kaloum-boulbinet');
    expect(screen.getByTestId('location')).toHaveTextContent('q=boubou');
  });

  it('page quittée avant la réponse : l’adresse du nouvel écran reste intacte', async () => {
    const { give } = later();
    renderApp('/');
    await userEvent.click(await nearMe());
    await userEvent.click(screen.getByRole('link', { name: 'Mes cartes' }));
    await screen.findByRole('heading', { name: 'Mes cartes de fidélité' });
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
    await userEvent.selectOptions(await area(), 'kaloum/kaloum-almamya');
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
    expect(await screen.findByRole('group', { name: 'Kaloum' })).toBeInTheDocument();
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
  const titles = () =>
    screen.queryAllByRole('article').map((a) => within(a).getByRole('link').textContent);
  const section = (name: string) => screen.getByRole('region', { name });
  const listings = () =>
    within(section('Annonces récentes'))
      .queryAllByRole('article')
      .map((a) => within(a).getByRole('link').textContent);
  const artisans = () =>
    within(section('Des savoir-faire à découvrir'))
      .queryAllByRole('article')
      .map((a) => within(a).getByRole('link').textContent);
  const ready = () => waitFor(() => expect(listings()).toHaveLength(6));

  it('la maquette : panneau, artisans avec note, annonces avec prix et compte', async () => {
    renderApp('/');
    await ready();
    expect(screen.getByText('Un produit. Un métier. Une adresse.')).toBeInTheDocument();
    expect(artisans()).toEqual([
      'Aissatou Diallo',
      'Mamadou Barry',
      'Ibrahima Sow',
      'Mariam Camara',
      'Fatoumata Keita',
    ]);
    const first = within(section('Des savoir-faire à découvrir')).getAllByRole('article')[0]!;
    expect(first).toHaveTextContent('Madina · 1,2 km');
    expect(first).toHaveTextContent('4,8/5');
    expect(first).toHaveTextContent('32 avis');
    expect(within(first).getByRole('link')).toHaveAttribute('href', '/shops/demo-aissatou');
    expect(screen.getByText('6 annonces affichées')).toBeInTheDocument();
    expect(listings()[0]).toBe('Robe sur mesure, tissu au choix');
    const listing = within(section('Annonces récentes')).getAllByRole('article')[0]!;
    expect(listing).toHaveTextContent('Madina · Service');
    expect(listing).toHaveTextContent('Voir la vitrine');
    expect(within(listing).getByRole('link')).toHaveAttribute('href', '/shops/demo-aissatou');
    expect(screen.queryByText(/common\./)).not.toBeInTheDocument();
  });

  it('commune inconnue dans l’adresse : toute la ville, comme l’affiche la liste', async () => {
    renderApp('/?commune=nimporte');
    await ready();
    expect(await area()).toHaveValue('');
  });

  it('le quartier choisi filtre les artisans et les annonces', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await ready();
    await user.selectOptions(await area(), 'matam/matam-hamdallaye');
    expect(await screen.findByText('Aucune annonce pour cette recherche')).toBeInTheDocument();
    expect(artisans()).toEqual([]);
    expect(screen.getByText('Aucun artisan d’exemple pour ce choix.')).toBeInTheDocument();
  });

  it('un métier choisi au-delà des six premiers reste visible', async () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ code: `m${i}`, name: `Métier ${i}` }));
    server.use(http.get(TRADES, () => HttpResponse.json(many)));
    renderApp('/?metier=m11');
    expect(await screen.findByRole('button', { name: 'Métier 11' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('filtre par recherche, métier et commune, et charge la suite', async () => {
    const user = userEvent.setup();
    const { container } = renderApp('/');
    await ready();
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    expect(listings()).toHaveLength(7);
    expect(screen.getByText('7 annonces affichées')).toBeInTheDocument();

    const search = screen.getByRole('searchbox', { name: 'Que cherchez-vous ?' });
    await user.type(search, 'vidange{Enter}');
    await waitFor(() => expect(listings()).toEqual(['Vidange complète et contrôle']));
    expect(artisans()).toEqual([]);
    await user.clear(search);
    await user.click(screen.getByRole('button', { name: 'Rechercher' }));
    await waitFor(() => expect(titles().length).toBeGreaterThan(6));

    const coiffure = await screen.findByRole('button', { name: 'Coiffure' });
    await user.click(coiffure);
    expect(coiffure).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() => expect(artisans()).toEqual(['Mariam Camara']));
    expect(listings()).toEqual(['Tresses collées et soin du cuir chevelu']);

    await user.selectOptions(await area(), 'kaloum');
    expect(await screen.findByText('Aucune annonce pour cette recherche')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Effacer les filtres' }));
    await ready();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('« Charger plus » : le focus va sur la première annonce ajoutée, pas en tête de page', async () => {
    const user = userEvent.setup();
    renderApp('/');
    await ready();
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    const added = within(section('Annonces récentes')).getAllByRole('article')[6]!;
    expect(within(added).getByRole('link')).toHaveFocus();
  });

  it('« Retour » depuis une vitrine : même hauteur, mêmes annonces chargées', async () => {
    const user = userEvent.setup();
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined);
    const height = (y: number) =>
      Object.defineProperty(window, 'scrollY', { configurable: true, value: y });
    renderApp('/');
    await ready();
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    height(4209);
    act(() => void window.dispatchEvent(new Event('scroll')));
    const last = within(section('Annonces récentes')).getAllByRole('article')[6]!;
    await user.click(within(last).getByRole('link'));
    height(0);
    await user.click(await screen.findByRole('button', { name: 'Retour' }));
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith(0, 4209));
    expect(listings()).toHaveLength(7);
    height(0);
  });

  it('nouvelle visite de l’accueil (pas un retour) : on repart du début', async () => {
    const user = userEvent.setup();
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined);
    renderApp('/');
    await ready();
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    await user.click(screen.getByRole('link', { name: 'Mes cartes' }));
    await user.click(await screen.findByRole('link', { name: 'Accueil' }));
    await ready();
    expect(scrollTo).not.toHaveBeenCalled();
  });

  it('la commune Matam montre les artisans de Madina', async () => {
    renderApp('/?commune=matam');
    await waitFor(() => expect(artisans()).toEqual(['Aissatou Diallo', 'Fatoumata Keita']));
  });
});
