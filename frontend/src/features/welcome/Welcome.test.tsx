/** FE-044 : accueil court des personnes qui découvrent l'application. */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

const KEY = 'boutik224.welcome';
const TITLE = 'Bienvenue sur Boutik224';
const HOME = 'Trouvez les bonnes mains, près de chez vous.';
const SEEK = 'Je suis client';
const PRESENT = 'Je présente mon activité';

beforeAll(() =>
  Promise.all([import('../../features/home/HomePage'), import('../../demo/HomeDemo')]),
);
beforeEach(() =>
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/shops/7/`, () =>
      HttpResponse.json(apiError('not_found', 'Introuvable.'), { status: 404 }),
    ),
  ),
);
afterEach(() => {
  Reflect.deleteProperty(navigator, 'geolocation');
  Reflect.deleteProperty(globalThis, 'Notification');
});

/** Un appareil neuf : rien de retenu. */
const first = (route = '/', options: Parameters<typeof renderApp>[1] = {}) =>
  renderApp(route, { firstVisit: true, ...options });

const welcome = () => screen.findByRole('heading', { level: 1, name: TITLE });
const home = () => screen.findByRole('heading', { level: 1, name: HOME });
const noWelcome = () =>
  expect(screen.queryByRole('heading', { name: TITLE })).not.toBeInTheDocument();
const address = () => screen.getByTestId('location').textContent;
const nav = () => screen.getByRole('navigation', { name: 'Navigation principale' });

const contents = (storage: Storage) =>
  Object.fromEntries(
    Array.from({ length: storage.length }, (_, i) => storage.key(i)!).map((key) => [
      key,
      storage.getItem(key),
    ]),
  );

describe('première visite sur l’accueil', () => {
  it('un seul écran : ce que c’est, ce qu’on peut faire, deux choix et « Passer »', async () => {
    const { container } = first();
    const title = await welcome();
    await waitFor(() => expect(title).toHaveFocus());
    expect(document.title).toBe('Bienvenue – Boutik224');
    const main = screen.getByRole('main');
    expect(main).toHaveTextContent('Pour les commerces et les artisans de Guinée.');
    const today = within(main).getByRole('list', { name: 'Aujourd’hui' });
    expect(within(today).getAllByRole('listitem')).toHaveLength(2);
    // Ce qui n'existe pas encore est dit « bientôt ».
    expect(main).toHaveTextContent('Bientôt : la recherche d’un commerce ou d’un artisan.');
    expect(within(main).getByRole('link', { name: SEEK })).toBeInTheDocument();
    expect(within(main).getByRole('link', { name: PRESENT })).toBeInTheDocument();
    expect(within(main).getByRole('link', { name: 'Passer' })).toBeInTheDocument();
    expect(main).toHaveTextContent('Ce choix ne vous engage à rien.');
    expect(screen.queryByRole('heading', { name: HOME })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('au clavier : du titre à « Passer », puis les deux choix', async () => {
    const user = userEvent.setup();
    first();
    const title = await welcome();
    await waitFor(() => expect(title).toHaveFocus());
    for (const name of ['Passer', SEEK, PRESENT]) {
      await user.tab();
      expect(screen.getByRole('link', { name })).toHaveFocus();
    }
  });

  it('ne demande rien : ni position, ni notifications, ni API, ni compte', async () => {
    const getCurrentPosition = vi.fn();
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: { getCurrentPosition },
    });
    const requestPermission = vi.fn();
    Object.defineProperty(globalThis, 'Notification', {
      configurable: true,
      value: { requestPermission, permission: 'default' },
    });
    const urls: string[] = [];
    const listener = ({ request }: { request: Request }) => void urls.push(request.url);
    server.events.on('request:start', listener);
    first();
    await welcome();
    server.events.removeListener('request:start', listener);
    expect(urls).toEqual([]);
    expect(getCurrentPosition).not.toHaveBeenCalled();
    expect(requestPermission).not.toHaveBeenCalled();
    expect(address()).toBe('/');
  });

  it('ne retient que « déjà vu » et n’est jamais remontré, même sans avoir choisi', async () => {
    const storage = memoryStorage();
    const view = first('/', { storage });
    await welcome();
    expect(contents(storage)).toEqual({ [KEY]: '1' });
    view.unmount();
    first('/', { storage });
    await home();
    noWelcome();
  });
});

describe('fermer l’accueil', () => {
  it.each(['Passer', SEEK])('« %s » mène à l’accueil, titre annoncé', async (name) => {
    const user = userEvent.setup();
    first();
    await welcome();
    await user.click(screen.getByRole('link', { name }));
    const title = await home();
    await waitFor(() => expect(title).toHaveFocus());
    noWelcome();
    expect(address()).toBe('/');
    // Quartier et métiers : ce qu'il y a pour chercher.
    expect(await screen.findByRole('combobox', { name: 'Votre quartier' })).toBeInTheDocument();
    expect(await screen.findByRole('list', { name: 'Métiers' })).toBeInTheDocument();
  });

  it('« Accueil » dans la navigation le ferme aussi', async () => {
    const user = userEvent.setup();
    first();
    await welcome();
    await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
    await home();
    noWelcome();
  });

  it('« Je présente mon activité » : connexion, puis création de vitrine, sans rien engager', async () => {
    const user = userEvent.setup();
    const writes: string[] = [];
    server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)));
    const listener = ({ request }: { request: Request }) => {
      if (request.method !== 'GET') writes.push(new URL(request.url).pathname);
    };
    server.events.on('request:start', listener);
    const view = first();
    await welcome();
    await user.click(screen.getByRole('link', { name: PRESENT }));
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
    expect(address()).toBe('/connexion');
    // Le titre de la page d'arrivée est annoncé.
    await waitFor(() =>
      expect(screen.getByRole('heading', { level: 1, name: 'Connexion' })).toHaveFocus(),
    );
    await user.type(screen.getByLabelText('Numéro de téléphone'), '622 12 34 56');
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Présenter mon activité' }),
    ).toBeInTheDocument();
    expect(address()).toBe('/vitrine/nouvelle');
    server.events.removeListener('request:start', listener);
    // Seule la connexion écrit : ni vitrine, ni rôle.
    expect(writes).toEqual(['/api/v1/auth/otp/', '/api/v1/auth/verify/']);
    await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
    await home();
    noWelcome();
    view.unmount();
  });
});

describe('jamais en travers du chemin', () => {
  it.each([
    '/shops/7',
    '/connexion',
    '/administration',
    '/vitrines',
    '/cartes',
    '/?q=pain',
    '/?metier=couture',
    '/?commune=matam',
    '/?quartier=matam-madina',
    '/#contenu',
    // Retour d'un lien que l'application ne connaît pas (paiement à venir) : renvoi à l'accueil.
    '/paiement/retour',
  ])('le lien direct %s s’ouvre sans accueil', async (route) => {
    const storage = memoryStorage();
    first(route, { storage });
    await screen.findByRole('main');
    await waitFor(() =>
      expect(screen.queryByRole('status', { name: /^Chargement/ })).not.toBeInTheDocument(),
    );
    noWelcome();
    expect(storage.getItem(KEY)).toBeNull();
  });

  // Suivi des réseaux sociaux : ni un filtre ni une ancre de l'application.
  it.each(['/?fbclid=abc', '/?utm_source=whatsapp', '/#_=_'])(
    'la racine avec %s est une première visite',
    async (route) => {
      first(route);
      expect(await welcome()).toBeInTheDocument();
    },
  );

  it.each(['/?commune=matam', '/#contenu'])(
    'depuis %s, « Accueil » reste sur l’accueil ; il s’affiche à la visite suivante',
    async (route) => {
      const user = userEvent.setup();
      first(route);
      await home();
      await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
      await home();
      noWelcome();
      await user.click(within(nav()).getByRole('link', { name: 'Mes cartes' }));
      await screen.findByRole('heading', { level: 1, name: 'Mes cartes de fidélité' });
      await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
      expect(await welcome()).toBeInTheDocument();
    },
  );

  it('session déjà enregistrée à l’ouverture : ni accueil, et retenu comme déjà vu', async () => {
    // Les personnes connectées avant la mise en service : un jeton, pas encore la clé.
    const storage = memoryStorage({ 'boutik224.refresh': 'refresh-1' });
    first('/', { storage });
    await home();
    noWelcome();
    expect(storage.getItem(KEY)).toBe('1');
  });

  it('après un lien direct, la première visite de l’accueil le montre', async () => {
    const user = userEvent.setup();
    first('/vitrines');
    await screen.findByRole('heading', { level: 1, name: 'Vitrines des artisans' });
    await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
    expect(await welcome()).toBeInTheDocument();
  });

  it('une personne connectée ne le voit pas, ni après sa déconnexion', async () => {
    const user = userEvent.setup();
    server.use(
      http.post(`${API}/api/v1/auth/logout/`, () => new HttpResponse(null, { status: 204 })),
    );
    server.use(
      http.get(`${API}/api/v1/auth/devices/`, () =>
        HttpResponse.json({ next: null, previous: null, results: [] }),
      ),
    );
    const storage = memoryStorage();
    const view = first('/', { storage, withSession: true });
    await home();
    noWelcome();
    await user.click(screen.getByRole('link', { name: 'Profil' }));
    await user.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    await waitFor(() => expect(address()).toBe('/'));
    await home();
    noWelcome();
    expect(storage.getItem(KEY)).toBe('1');
    view.unmount();
    first('/', { storage });
    await home();
    noWelcome();
  });

  it('connexion après le démarrage, sur une autre page : retenu comme déjà vu', async () => {
    const storage = memoryStorage();
    first('/vitrines', { storage, withSession: true });
    await screen.findByRole('main');
    expect(storage.getItem(KEY)).toBe('1');
  });
});

describe('stockage refusé ou plein', () => {
  const refused = (reading: boolean): Storage => {
    const storage = memoryStorage();
    const fail = () => {
      throw new DOMException('refusé', reading ? 'SecurityError' : 'QuotaExceededError');
    };
    return {
      ...storage,
      setItem: fail,
      ...(reading && { getItem: fail, removeItem: fail }),
    };
  };

  it.each([
    ['refusé', true],
    ['plein', false],
  ])('%s : faute de pouvoir le retenir, l’accueil habituel, sans erreur', async (_, reading) => {
    const user = userEvent.setup();
    first('/', { storage: refused(reading) });
    await home();
    noWelcome();
    await user.click(within(nav()).getByRole('link', { name: 'Mes cartes' }));
    await screen.findByRole('heading', { level: 1, name: 'Mes cartes de fidélité' });
    await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
    await home();
    noWelcome();
    // Il reste disponible à la demande.
    await user.click(screen.getByRole('link', { name: 'Découvrir Boutik224' }));
    await welcome();
    await user.click(screen.getByRole('link', { name: 'Passer' }));
    await home();
  });
});

describe('revoir l’accueil', () => {
  it.each([false, true])(
    'par le lien discret de l’accueil (connectée : %s), puis retour',
    async (withSession) => {
      const user = userEvent.setup();
      renderApp('/', { withSession });
      await home();
      await user.click(screen.getByRole('link', { name: 'Découvrir Boutik224' }));
      const title = await welcome();
      await waitFor(() => expect(title).toHaveFocus());
      expect(address()).toBe('/bienvenue');
      await user.click(screen.getByRole('link', { name: 'Passer' }));
      const back = await home();
      await waitFor(() => expect(back).toHaveFocus());
      expect(address()).toBe('/');
    },
  );

  it('ouvrir /bienvenue sur un appareil neuf compte comme vu', async () => {
    const user = userEvent.setup();
    first('/bienvenue');
    await welcome();
    await user.click(screen.getByRole('link', { name: SEEK }));
    await home();
    noWelcome();
  });
});

describe('une fois fermé, il ne revient pas', () => {
  it.each(['Passer', SEEK, 'Accueil'])(
    'après « %s » : ni ancre, ni « Accueil », ni retour ou avance',
    async (name) => {
      const user = userEvent.setup();
      const view = first();
      await welcome();
      const link =
        name === 'Accueil'
          ? within(nav()).getByRole('link', { name })
          : screen.getByRole('link', { name });
      await user.click(link);
      await home();
      await view.visit('/#contenu');
      noWelcome();
      await user.click(within(nav()).getByRole('link', { name: 'Accueil' }));
      await view.visit('/#contenu');
      noWelcome();
      await view.back();
      noWelcome();
      await view.back();
      noWelcome();
    },
  );

  it('encore ouvert, le lien d’évitement le garde', async () => {
    const view = first();
    await welcome();
    await view.visit('/#contenu');
    expect(await welcome()).toBeInTheDocument();
  });

  it.each(['Passer', SEEK])(
    '« %s » remplace l’écran : « retour » n’y revient pas',
    async (name) => {
      const user = userEvent.setup();
      const view = renderApp('/');
      await home();
      await user.click(screen.getByRole('link', { name: 'Découvrir Boutik224' }));
      await welcome();
      await user.click(screen.getByRole('link', { name }));
      await home();
      await view.back();
      await home();
      expect(address()).toBe('/');
      noWelcome();
    },
  );

  it('revenir en arrière sur l’accueil ne reprend pas le focus', async () => {
    const user = userEvent.setup();
    const view = renderApp('/bienvenue');
    await welcome();
    await user.click(screen.getByRole('link', { name: 'Passer' }));
    const title = await home();
    await waitFor(() => expect(title).toHaveFocus());
    await user.click(within(nav()).getByRole('link', { name: 'Mes cartes' }));
    await screen.findByRole('heading', { level: 1, name: 'Mes cartes de fidélité' });
    await view.back();
    expect(await home()).not.toHaveFocus();
  });
});
