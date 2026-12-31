import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { adminHandlers, adminProfile, exampleDashboard as example } from './adminMocks';

beforeAll(() => Promise.all([import('./AdminLayout'), import('./AdminDashboardPage')]));

const DASHBOARD = `${API}/api/v1/backoffice/dashboard/`;

beforeEach(() => server.use(...adminHandlers()));

/** Note les durées demandées au serveur. */
function spyDays(answer: () => Response = () => HttpResponse.json(example)) {
  const asked: (string | null)[] = [];
  server.use(
    http.get(DASHBOARD, ({ request }) => {
      asked.push(new URL(request.url).searchParams.get('days'));
      return answer();
    }),
  );
  return asked;
}

const open = (route = '/administration', options = {}) =>
  renderApp(route, { withSession: true, ...options });
const loaded = () => screen.findByRole('heading', { name: 'Inscriptions', level: 3 });
/** La carte d'un indicateur, repérée par son titre. */
const card = (name: string) => screen.getByRole('heading', { name }).closest('li')!;
const location = () => screen.getByTestId('location').textContent;
const nav = () => screen.getByRole('navigation', { name: 'Navigation principale' });

function dashboardWith(patch: {
  period?: Partial<typeof example.period>;
  previous?: Partial<typeof example.previous>;
}) {
  const dashboard = {
    ...example,
    period: { ...example.period, ...patch.period },
    previous: { ...example.previous, ...patch.previous },
  };
  server.use(...adminHandlers(dashboard));
}

describe('accès', () => {
  it('sans session : la connexion', async () => {
    renderApp('/administration');
    await waitFor(() => expect(location()).toBe('/connexion'));
  });

  it.each(['client', 'pro', 'ambassador', 'moderator'])(
    'compte %s : réservé aux administrateurs, sans demander les chiffres',
    async (role) => {
      const asked = spyDays();
      server.use(
        http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })),
      );
      open();
      expect(
        await screen.findByRole('heading', { name: 'Réservé aux administrateurs' }),
      ).toBeInTheDocument();
      expect(screen.getByRole('link', { name: 'Accueil' })).toBeInTheDocument();
      expect(asked).toEqual([]);
      expect(within(nav()).queryByRole('link', { name: 'Admin' })).not.toBeInTheDocument();
    },
  );

  it('administrateur : l’entrée de navigation est la page courante', async () => {
    open();
    await loaded();
    expect(within(nav()).getByRole('link', { name: 'Admin' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    const sections = screen.getByRole('navigation', { name: 'Administration' });
    expect(within(sections).getByRole('link', { name: 'Tableau de bord' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('administrateur : le profil mène à l’administration', async () => {
    open('/profil');
    await userEvent.click(await screen.findByRole('link', { name: 'Ouvrir l’administration' }));
    await loaded();
    expect(location()).toBe('/administration');
  });

  it('autre compte : rien sur le profil ni dans la navigation', async () => {
    server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)));
    open('/profil');
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    expect(screen.queryByRole('link', { name: /administration/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Admin' })).not.toBeInTheDocument();
  });

  it('403 (compte sans accès au back-office) : une page claire, une seule demande', async () => {
    const asked = spyDays(() =>
      HttpResponse.json(apiError('permission_denied', 'Interdit'), { status: 403 }),
    );
    open();
    expect(await screen.findByRole('heading', { name: 'Accès refusé' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Réessayer' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 3 })).not.toBeInTheDocument();
    await delay(50);
    expect(asked).toEqual(['30']);
    expect(location()).toBe('/administration');
  });

  it('403 après une première lecture : plus aucun chiffre à l’écran', async () => {
    open();
    await loaded();
    await userEvent.click(screen.getByRole('link', { name: '7 jours' }));
    await waitFor(() => expect(location()).toBe('/administration?days=7'));
    await loaded();
    server.use(
      http.get(DASHBOARD, () =>
        HttpResponse.json(apiError('permission_denied', 'Interdit'), { status: 403 }),
      ),
    );
    // Les chiffres des 30 jours sont gardés mais périmés : ils sont relus en revenant dessus.
    const later = Date.now() + 60_000;
    vi.spyOn(Date, 'now').mockReturnValue(later);
    await userEvent.click(screen.getByRole('link', { name: '30 jours' }));
    expect(await screen.findByRole('heading', { name: 'Accès refusé' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 3 })).not.toBeInTheDocument();
    expect(screen.queryByText('120')).not.toBeInTheDocument();
    expect(document.title).toBe('Accès refusé – Boutik224');
    vi.restoreAllMocks();
  });

  it.each([
    ['en cours', () => delay('infinite'), 'status'],
    [
      'en erreur',
      () => HttpResponse.json(apiError('server_error', 'Panne'), { status: 500 }),
      'alert',
    ],
  ] as const)('profil %s : la page et l’onglet ont un titre', async (_, answer, role) => {
    server.use(http.get(`${API}/api/v1/me/`, async () => (await answer()) as Response));
    open();
    await screen.findByRole(role);
    expect(screen.getByRole('heading', { level: 1, name: 'Administration' })).toBeInTheDocument();
    expect(document.title).toBe('Administration – Boutik224');
  });

  it('compte non administrateur : l’onglet nomme la page', async () => {
    server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)));
    open();
    await screen.findByRole('heading', { level: 1, name: 'Réservé aux administrateurs' });
    expect(document.title).toBe('Réservé aux administrateurs – Boutik224');
  });

  it('403 dès la première lecture : l’onglet nomme la page', async () => {
    spyDays(() => HttpResponse.json(apiError('permission_denied', 'Interdit'), { status: 403 }));
    open();
    await screen.findByRole('heading', { level: 1, name: 'Accès refusé' });
    expect(document.title).toBe('Accès refusé – Boutik224');
  });

  it('adresse avec une barre finale : la section reste marquée', async () => {
    open('/administration/');
    await loaded();
    const sections = screen.getByRole('navigation', { name: 'Administration' });
    expect(within(sections).getByRole('link', { name: 'Tableau de bord' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('401 et rafraîchissement refusé : la connexion, sans chiffres', async () => {
    server.use(
      http.get(DASHBOARD, () =>
        HttpResponse.json(apiError('invalid_token', 'Jeton refusé'), { status: 401 }),
      ),
      http.post(`${API}/api/v1/auth/refresh/`, () =>
        HttpResponse.json(apiError('invalid_token', 'Jeton refusé'), { status: 401 }),
      ),
    );
    open('/administration?days=7');
    await waitFor(() => expect(location()).toBe('/connexion'));
    expect(screen.queryByText('Inscriptions')).not.toBeInTheDocument();
  });

  it('la fin de la session retire les chiffres, et rien n’est gardé sur le téléphone', async () => {
    const storage = memoryStorage();
    const tabStorage = memoryStorage();
    const { services } = open('/administration', { storage, tabStorage });
    await loaded();
    const kept = [storage, tabStorage].flatMap((s) =>
      Array.from({ length: s.length }, (_, i) => `${s.key(i)}=${s.getItem(s.key(i)!)}`),
    );
    expect(kept.join()).not.toMatch(/admin|dashboard|850000|Fanta/i);
    server.use(http.get(DASHBOARD, () => delay('infinite')));
    act(() => services.tokens.clear());
    await waitFor(() => expect(location()).toBe('/connexion'));
    act(() => services.tokens.set({ access: 'access-2', refresh: 'refresh-2' }));
    expect(screen.queryByText(/850 000/)).not.toBeInTheDocument();
  });

  it('profil illisible : erreur puis nouvel essai', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        ++calls === 1
          ? HttpResponse.json(apiError('server_error', 'Panne'), { status: 500 })
          : HttpResponse.json(adminProfile),
      ),
    );
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Réessayer' }));
    await loaded();
  });
});

describe('période', () => {
  it('30 jours par défaut, avec des dates en français', async () => {
    const asked = spyDays();
    open();
    await loaded();
    expect(asked).toEqual(['30']);
    expect(screen.getByRole('link', { name: '30 jours' })).toHaveAttribute('aria-current', 'true');
    expect(screen.getByText('Du 2 décembre 2026 au 31 décembre 2026')).toBeInTheDocument();
    expect(
      screen.getByText('Comparé à la période du 2 novembre 2026 au 1 décembre 2026.', {
        exact: false,
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/aujourd’hui, qui n’est pas terminé/)).toBeInTheDocument();
  });

  it('le choix est reflété dans l’adresse et demandé au serveur', async () => {
    const asked = spyDays();
    open();
    await loaded();
    await userEvent.click(screen.getByRole('link', { name: '7 jours' }));
    await loaded();
    expect(location()).toBe('/administration?days=7');
    expect(screen.getByRole('link', { name: '7 jours' })).toHaveAttribute('aria-current', 'true');
    expect(asked).toEqual(['30', '7']);
  });

  it.each([
    ['?days=90', '90'],
    ['?days=12', '30'],
    ['?days=abc', '30'],
  ])('adresse %s : %s jours', async (search, days) => {
    const asked = spyDays();
    open(`/administration${search}`);
    await loaded();
    expect(asked).toEqual([days]);
  });
});

describe('indicateurs', () => {
  it('chaque chiffre, sa valeur précédente et son évolution', async () => {
    open();
    await loaded();
    const expected: [string, ...string[]][] = [
      ['Inscriptions', '120', 'Période précédente : 100', 'Hausse de 20 %'],
      ['Clients', '104', 'Période précédente : 90', 'Hausse de 15,6 %'],
      ['Professionnels', '14', 'Période précédente : 10', 'Hausse de 40 %'],
      ['Ambassadeurs', '2', 'Période précédente : 0', 'Hausse (pas de pourcentage)'],
      ['Pros actifs', '42', 'Période précédente : 40', 'Hausse de 5 %'],
      ['Avis donnés', '61', 'Période précédente : 61', 'Stable'],
      ['Note moyenne', '4,38 sur 5', 'Période précédente : 4,5 sur 5', 'Baisse de 0,12 point'],
      ['Encaissé', '850 000 GNF', 'Période précédente : 500 000 GNF', 'Hausse de 70 %'],
      ['Remboursé', '50 000 GNF', 'Période précédente : 25 000 GNF', 'Hausse de 100 %'],
      ['Net', '800 000 GNF', 'Période précédente : 475 000 GNF', 'Hausse de 68,4 %'],
      ['SMS envoyés', '1 930', 'Période précédente : 2 000', 'Baisse de 3,5 %'],
      [
        'Coût des SMS (estimation)',
        '482 500 GNF',
        'Période précédente : 500 000 GNF',
        'Baisse de 3,5 %',
      ],
    ];
    for (const [name, ...texts] of expected) {
      for (const text of texts) expect(card(name)).toHaveTextContent(text);
    }
    expect(card('Pros actifs')).toHaveTextContent('Vitrines actives aujourd’hui : 57');
    expect(card('À rembourser aujourd’hui')).toHaveTextContent('25 000 GNF');
    expect(card('À rembourser aujourd’hui')).not.toHaveTextContent('Période précédente');
  });

  it('la rétention des deux périodes n’est pas présentée comme une évolution', async () => {
    open();
    await loaded();
    const retention = card('Rétention');
    expect(retention).toHaveTextContent('76,3 %');
    expect(retention).toHaveTextContent('Période précédente : 60 %');
    expect(retention).not.toHaveTextContent(/Hausse|Baisse|Stable/);
    expect(retention).toHaveTextContent('ne se comparent pas directement');
  });

  it('sans base de comparaison, sans avis, coût inconnu', async () => {
    dashboardWith({
      period: {
        retention: null,
        reviews: 0,
        review_average: null,
        sms: { sent: 12, cost: null, providers_without_price: ['aggregator', 'operator'] },
      },
    });
    open();
    await loaded();
    expect(card('Rétention')).toHaveTextContent('Pas de base de comparaison');
    expect(card('Rétention')).not.toHaveTextContent(/(^|\D)0 %/);
    expect(card('Note moyenne')).toHaveTextContent('Aucun avis');
    expect(card('Note moyenne')).toHaveTextContent('Pas d’évolution');
    const cost = card('Coût des SMS (estimation)');
    expect(cost).toHaveTextContent('Coût inconnu');
    expect(cost).toHaveTextContent('Prix non réglé pour : aggregator, operator');
    expect(cost).toHaveTextContent('Pas d’évolution');
    expect(cost).not.toHaveTextContent(/(^|\D)0 GNF/);
  });

  it('les valeurs précédentes inconnues sont dites de la même façon', async () => {
    dashboardWith({
      previous: {
        retention: null,
        review_average: null,
        sms: { sent: 3, cost: null, providers_without_price: ['operator'] },
      },
    });
    open();
    await loaded();
    expect(card('Rétention')).toHaveTextContent('Période précédente : pas de base de comparaison');
    expect(card('Note moyenne')).toHaveTextContent('Période précédente : aucun avis');
    expect(card('Coût des SMS (estimation)')).toHaveTextContent(
      'Période précédente : coût inconnu (prix non réglé pour : operator)',
    );
  });

  it('un net négatif reste lisible, sans pourcentage', async () => {
    dashboardWith({ period: { revenue: { collected: 10000, refunded: 60000, net: -50000 } } });
    open();
    await loaded();
    expect(card('Net')).toHaveTextContent('-50 000 GNF');
    expect(card('Net')).toHaveTextContent('Plus de remboursé que d’encaissé');
    expect(card('Net')).toHaveTextContent('Baisse (pas de pourcentage)');
  });

  it.each([
    [193010, 193000, 'Hausse de moins de 0,1 %'],
    [192990, 193000, 'Baisse de moins de 0,1 %'],
  ])('variation infime : %s après %s', async (current, before, text) => {
    dashboardWith({
      period: { sms: { sent: current, cost: 1, providers_without_price: [] } },
      previous: { sms: { sent: before, cost: 1, providers_without_price: [] } },
    });
    open();
    await loaded();
    expect(card('SMS envoyés')).toHaveTextContent(text);
  });

  it('l’aide dit qui est compté dans les inscriptions et perdu pour la rétention', async () => {
    open();
    await loaded();
    expect(card('Inscriptions')).toHaveTextContent(
      'classés par leur rôle actuel, supprimés depuis compris. L’équipe interne n’est pas comptée.',
    );
    expect(card('Rétention')).toHaveTextContent(
      'Une vitrine fermée ou suspendue depuis, ou dont le compte est désactivé, est perdue.',
    );
  });

  it('une aide dit ce que comptent pro actif, rétention et encaissé', async () => {
    open();
    await loaded();
    for (const [name, question, answer] of [
      [
        'Pros actifs',
        'Qu’est-ce qu’un pro actif ?',
        /annonce publiée ou un passage client confirmé/,
      ],
      ['Rétention', 'Que mesure la rétention ?', /encore actifs/],
      ['Encaissé', 'Que veut dire « encaissé » ?', /paiements confirmés/],
    ] as const) {
      const scope = within(card(name));
      const details = scope.getByText(question).closest('details')!;
      expect(details).not.toHaveAttribute('open');
      await userEvent.click(scope.getByText(question));
      expect(details).toHaveAttribute('open');
      expect(scope.getByText(answer)).toBeInTheDocument();
    }
  });

  it('plateforme vide : on le dit, les chiffres restent', async () => {
    const empty = {
      signups: { total: 0, client: 0, pro: 0, ambassador: 0 },
      active_pros: 0,
      retention: null,
      reviews: 0,
      review_average: null,
      revenue: { collected: 0, refunded: 0, net: 0 },
      sms: { sent: 0, cost: 0, providers_without_price: [] },
    };
    server.use(
      ...adminHandlers({
        period: { ...example.period, ...empty },
        previous: { ...example.previous, ...empty },
        active_shops: 0,
        refunds_due: 0,
      }),
    );
    open();
    await loaded();
    expect(screen.getByText('Aucune activité sur ces deux périodes pour le moment.')).toBeVisible();
    expect(card('Inscriptions')).toHaveTextContent('Stable');
  });

  it('période vide après une période active : la plateforme n’est pas dite vide', async () => {
    server.use(
      http.get(DASHBOARD, () =>
        HttpResponse.json({
          ...example,
          period: {
            ...example.period,
            signups: { total: 0, client: 0, pro: 0, ambassador: 0 },
            active_pros: 0,
            reviews: 0,
            revenue: { collected: 0, refunded: 0, net: 0 },
            sms: { sent: 0, cost: 0, providers_without_price: [] },
          },
          active_shops: 0,
          refunds_due: 0,
        }),
      ),
    );
    open();
    await loaded();
    expect(screen.queryByText(/Aucune activité/)).not.toBeInTheDocument();
  });

  it('une plateforme active n’est pas dite vide', async () => {
    open();
    await loaded();
    expect(screen.queryByText(/Aucune activité/)).not.toBeInTheDocument();
  });

  it('n’a pas de problème d’accessibilité détecté', async () => {
    const { container } = open();
    await loaded();
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('états', () => {
  it('un squelette pendant le chargement', async () => {
    server.use(http.get(DASHBOARD, () => delay('infinite')));
    open();
    expect(await screen.findByRole('status', { name: 'Chargement des indicateurs' })).toBeVisible();
    expect(screen.getByRole('link', { name: '7 jours' })).toBeInTheDocument();
  });

  it('erreur du serveur puis nouvel essai', async () => {
    let fail = true;
    server.use(
      http.get(DASHBOARD, () =>
        fail
          ? HttpResponse.json(apiError('server_error', 'Panne'), { status: 500 })
          : HttpResponse.json(example),
      ),
    );
    open();
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    fail = false;
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await loaded();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('trop de demandes : le délai est dit', async () => {
    server.use(
      http.get(DASHBOARD, () =>
        HttpResponse.json(apiError('rate_limited', 'Doucement'), {
          status: 429,
          headers: { 'Retry-After': '90' },
        }),
      ),
    );
    open();
    expect(await screen.findByRole('alert')).toHaveTextContent('Réessayez dans 2 minutes');
  });

  it('réseau coupé : un message et un nouvel essai', async () => {
    server.use(http.get(DASHBOARD, () => HttpResponse.error()));
    open('/administration', { sleep: () => Promise.resolve() });
    expect(await screen.findByRole('alert')).toHaveTextContent('Pas de connexion');
    expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
  });

  it('hors ligne : l’écran a besoin du réseau', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    open();
    expect(
      await screen.findByText('Hors ligne. Cet écran a besoin du réseau.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Administration' })).toBeInTheDocument();
    expect(document.title).toBe('Administration – Boutik224');
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });

  it('hors ligne : les chiffres lus restent, une autre période attend le réseau', async () => {
    open();
    await loaded();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    expect(card('Inscriptions')).toHaveTextContent('120');
    await userEvent.click(screen.getByRole('link', { name: '7 jours' }));
    expect(
      await screen.findByText('Hors ligne. Cet écran a besoin du réseau.'),
    ).toBeInTheDocument();
    expect(screen.queryByText('120')).not.toBeInTheDocument();
    expect(
      screen.queryByRole('status', { name: 'Chargement des indicateurs' }),
    ).not.toBeInTheDocument();
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });
});
