import { onlineManager } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import { resetDemoCards } from '../../demo/cards';
import '../../i18n';
import { BRAND_NAME } from '../../config/brand';
import { memoryStorage, renderApp } from '../../test/render';
import type { CardView } from './cards';
import CardsPage, { type CardsSource } from './CardsPage';

const card = (patch: Partial<CardView> = {}): CardView => ({
  id: 'c1',
  shopName: 'Salon Fanta',
  trade: 'coiffure',
  tradeName: 'Coiffure',
  quartier: 'Taouyah',
  stamps: 6,
  total: 10,
  reward: 'Une coiffure offerte',
  lastVisit: '2026-12-20T10:00:00Z',
  ...patch,
});

const source = (cards: CardView[]): CardsSource => ({ load: () => Promise.resolve(cards) });

/** Le « retour » du téléphone, et un onglet de navigation vers la liste. */
function History() {
  const navigate = useNavigate();
  return (
    <>
      <button type="button" tabIndex={-1} onClick={() => navigate(-1)}>
        retour du téléphone
      </button>
      <button type="button" tabIndex={-1} onClick={() => navigate('/cartes')}>
        onglet Cartes
      </button>
    </>
  );
}

function show(from: CardsSource | null, path = '/cartes') {
  const services = createServices({ baseUrl: 'http://api.test', storage: memoryStorage() });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders services={services}>
        <History />
        <Routes>
          <Route path="/cartes" element={<CardsPage source={from} />} />
          <Route path="/cartes/:cardId" element={<CardsPage source={from} />} />
        </Routes>
      </AppProviders>
    </MemoryRouter>,
  );
}

const title = (name = 'Mes cartes de fidélité') => screen.findByRole('heading', { level: 1, name });
const patterns = () => document.querySelectorAll('svg pattern');
function goOffline() {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
  act(() => void window.dispatchEvent(new Event('offline')));
}
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

// Modules différés chargés d'avance : React les obtient aussitôt, au lieu de les recevoir après la
// fin du test qui les a demandés (avertissement act(...) dans le test suivant).
beforeAll(() =>
  Promise.all([
    import('../../demo/DemoFooter'),
    import('../../demo/CardsDemo'),
    import('./CardsPage'),
  ]),
);

describe('liste des cartes', () => {
  const cards = [
    card(),
    card({ id: 'c2', shopName: 'Atelier Fil', trade: 'couture', stamps: 5, total: 5 }),
    card({ id: 'c3', shopName: 'Garage Barry', trade: 'mecanique-moto', stamps: 3, total: 12 }),
  ];

  it('toutes les cartes en entier, la plus avancée d’abord et seule encadrée du motif', async () => {
    const { container } = show(source(cards));
    await title();
    const articles = await screen.findAllByRole('article');
    expect(articles.map((a) => within(a).getByRole('heading').textContent)).toEqual([
      'Atelier Fil',
      'Salon Fanta',
      'Garage Barry',
    ]);
    expect(articles[0]).toHaveTextContent('5 tampons sur 5');
    expect(articles[0]).toHaveTextContent('Récompense disponible');
    expect(articles[1]).toHaveTextContent('Taouyah');
    expect(articles[1]).toHaveTextContent('Coiffure');
    expect(articles[1]).toHaveTextContent('6 tampons sur 10');
    expect(articles[1]).toHaveTextContent('Encore 4 tampons');
    expect(articles[1]).toHaveTextContent('Votre récompense');
    expect(articles[0]!.querySelector('pattern')).not.toBeNull();
    expect(patterns()).toHaveLength(1);
    // Une seule récompense : sa carte le dit déjà, pas de résumé au-dessus.
    expect(screen.queryByText(/^\d+ récompenses? disponibles?$/)).not.toBeInTheDocument();
    expect(screen.getByText(/Disponibles hors ligne sur cet appareil/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('au clavier : le nom de chaque carte ouvre son détail', async () => {
    const user = userEvent.setup();
    show(source(cards));
    await screen.findAllByRole('article');
    await user.tab();
    expect(screen.getByRole('link', { name: 'Atelier Fil' })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole('link', { name: 'Salon Fanta' })).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(await title('Salon Fanta')).toBeInTheDocument();
  });

  it('deux récompenses : chacune le dit, et un résumé les compte', async () => {
    show(source([card({ stamps: 10 }), card({ id: 'c2', shopName: 'Atelier', stamps: 10 })]));
    for (const article of await screen.findAllByRole('article'))
      expect(article).toHaveTextContent('Récompense disponible');
    expect(screen.getByText('2 récompenses disponibles')).toBeInTheDocument();
  });

  it('validité et QR code quand la carte les porte', async () => {
    show(source([card({ validUntil: '2027-06-30', qrValue: 'https://exemple.invalid/c1' })]));
    const article = await screen.findByRole('article');
    expect(article).toHaveTextContent('Valable jusqu’au 30 juin 2027');
    expect(
      await within(article).findByRole('img', {
        name: 'Présentez ce QR code au professionnel',
      }),
    ).toBeInTheDocument();
    expect(article).toHaveTextContent('Il confirme votre prestation et ajoute votre tampon.');
  });

  it('nombreuses cartes : par dix, puis « Charger plus »', async () => {
    const user = userEvent.setup();
    show(source(many(26)));
    expect(await rows()).toHaveLength(10);
    await user.click(more());
    expect(await rows()).toHaveLength(20);
    await user.click(more());
    expect(await rows()).toHaveLength(26);
    expect(screen.queryByRole('button', { name: 'Charger plus' })).not.toBeInTheDocument();
  });

  it('nom long : entier, jamais coupé', async () => {
    const long = 'Cuisine et traiteur de la voisine du grand marché de Cosa '.repeat(3).trim();
    show(source([card(), card({ id: 'c2', shopName: long, stamps: 1 })]));
    expect(await screen.findByText(long)).toBeInTheDocument();
  });
});

describe('détail d’une carte', () => {
  it('la carte, le lieu, le dernier passage et quoi faire ; un seul motif', async () => {
    const { container } = show(source([card()]), '/cartes/c1');
    await title('Salon Fanta');
    expect(screen.getByRole('article')).toHaveTextContent('6 tampons sur 10');
    expect(screen.getByRole('article')).toHaveTextContent('Coiffure');
    expect(screen.getByRole('article')).toHaveTextContent('Taouyah');
    expect(screen.getByText('20 décembre')).toBeInTheDocument();
    expect(
      screen.getByText('À chaque passage confirmé, le commerçant ajoute un tampon.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Toutes mes cartes' })).toHaveAttribute(
      'href',
      '/cartes',
    );
    expect(patterns()).toHaveLength(1);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('carte complète : présenter la récompense', async () => {
    show(source([card({ stamps: 10, justStamped: true })]), '/cartes/c1');
    await title('Salon Fanta');
    expect(screen.getByText('Récompense disponible')).toBeInTheDocument();
    expect(
      screen.getByText('Montrez cette carte au commerçant : il valide votre récompense.'),
    ).toBeInTheDocument();
    expect(document.querySelectorAll('[data-new="true"]')).toHaveLength(1);
  });

  it('carte inconnue : on le dit, avec le retour à la liste', async () => {
    show(source([card()]), '/cartes/inconnue');
    expect(await title('Carte introuvable')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Toutes mes cartes' })).toBeInTheDocument();
    expect(patterns()).toHaveLength(1);
  });
});

describe('états', () => {
  it('chargement', async () => {
    show({ load: () => new Promise<never>(() => undefined) });
    expect(await screen.findByRole('status', { name: 'Chargement' })).toBeInTheDocument();
  });

  it('aucune carte : comment en obtenir une', async () => {
    const { container } = show(source([]));
    expect(await screen.findByRole('heading', { name: 'Pas encore de carte' })).toBeInTheDocument();
    expect(screen.getByText(/quand un commerçant confirme votre passage/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toHaveAttribute('href', '/');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('erreur, puis « Réessayer »', async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error('x')).mockResolvedValue([card()]);
    show({ load });
    expect(await screen.findByRole('alert')).toHaveTextContent('Impossible de lire vos cartes.');
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByRole('article')).toBeInTheDocument();
  });

  it('hors ligne : les cartes du téléphone s’ouvrent, et on le dit', async () => {
    goOffline();
    show(source([card()]));
    expect(await screen.findByRole('article')).toBeInTheDocument();
    expect(screen.getByText('Vos cartes restent consultables sans réseau.')).toBeInTheDocument();
  });

  it('hors ligne et illisible : il faut le réseau', async () => {
    goOffline();
    show({ load: () => Promise.reject(new Error('x')) });
    expect(
      await screen.findByText('Hors ligne. Vos cartes s’afficheront au retour du réseau.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});

describe('production : pas encore de fidélité', () => {
  it('dit à quoi serviront les cartes, sans fausse carte, sans bouton mort ni connexion', async () => {
    const { container } = show(null);
    expect(await title('Vos cartes de fidélité arrivent bientôt')).toBeInTheDocument();
    expect(screen.getByText('Bientôt disponible')).toBeInTheDocument();
    const steps = screen.getByRole('list', { name: 'À quoi elles serviront' });
    expect(within(steps).getAllByRole('listitem')).toHaveLength(3);
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
    expect(within(screen.getByRole('main')).queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getAllByRole('link').map((l) => l.textContent)).toEqual(['Retour à l’accueil']);
    expect(container.textContent).not.toMatch(/sur \d+ tampons|connect|démonstration/i);
    expect(patterns()).toHaveLength(1);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('démonstration, dans l’application', () => {
  const nav = () => screen.getByRole('navigation', { name: 'Navigation principale' });
  const stampButton = () =>
    screen.findByRole('button', { name: 'Recevoir un tampon de démonstration' });
  beforeEach(resetDemoCards);

  it('les deux cartes de la maquette, signalées par le pied de page, sans session ni appel', async () => {
    const { container, storage } = renderApp('/cartes');
    await title();
    const articles = await screen.findAllByRole('article');
    expect(articles[0]).toHaveTextContent('Atelier Aissatou');
    expect(articles[0]).toHaveTextContent('7 tampons sur 10');
    expect(articles[0]).toHaveTextContent('Une retouche simple offerte');
    expect(articles[0]).toHaveTextContent('Valable jusqu’au 30 juin 2027');
    expect(articles[1]).toHaveTextContent('Salon Mariam');
    expect(articles[1]).toHaveTextContent('3 tampons sur 8');
    expect(await screen.findByText(/Données de démonstration ·/)).toBeInTheDocument();
    await screen.findAllByRole('img', { name: /QR code/ });
    expect(patterns()).toHaveLength(1);
    await waitFor(() => expect(screen.getByRole('banner').querySelector('pattern')).toBeNull());
    expect(storage.length).toBe(0);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('un tampon de démonstration : la carte avance, c’est dit, « Fermer » referme', async () => {
    const user = userEvent.setup();
    renderApp('/cartes');
    const button = await stampButton();
    await user.click(button);
    expect(await screen.findByText('Tampon ajouté. Votre carte est à jour.')).toBeInTheDocument();
    const first = screen.getAllByRole('article')[0]!;
    await waitFor(() => expect(first).toHaveTextContent('8 tampons sur 10'));
    expect(first.querySelectorAll('[data-new="true"]')).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: 'Fermer' }));
    expect(screen.queryByText('Tampon ajouté. Votre carte est à jour.')).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });

  it('carte pleine : le bouton reste en place, sans effet', async () => {
    const user = userEvent.setup();
    renderApp('/cartes');
    const button = await stampButton();
    for (let i = 0; i < 4; i++) await user.click(button);
    const first = screen.getAllByRole('article')[0]!;
    await waitFor(() => expect(first).toHaveTextContent('10 tampons sur 10'));
    expect(button).toHaveAttribute('aria-disabled', 'true');
    expect(button).toHaveFocus();
  });

  it('l’onglet « Mes cartes » reste actif dans le détail', async () => {
    renderApp('/cartes');
    await userEvent.click(await screen.findByRole('link', { name: 'Salon Mariam' }));
    await screen.findByRole('link', { name: 'Toutes mes cartes' });
    expect(within(nav()).getByRole('link', { name: 'Mes cartes' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });
});

const many = (count: number) =>
  Array.from({ length: count }, (_, i) => card({ id: `c${i}`, shopName: `Boutique ${i}` }));
const list = () => screen.findByRole('list', { name: 'Mes cartes' });
const rows = async () => within(await list()).getAllByRole('link');
const heading = (name: string) => screen.getByRole('heading', { level: 1, name });
const more = () => screen.getByRole('button', { name: 'Charger plus' });
const backLink = () => screen.getByRole('link', { name: 'Toutes mes cartes' });

describe('focus, annonce et place gardée', () => {
  const two = [card({ stamps: 9 }), card({ id: 'c2', shopName: 'Atelier Fil', stamps: 1 })];

  it('à l’ouverture du détail, le focus va sur le nom de la boutique', async () => {
    const user = userEvent.setup();
    show(source(two));
    await user.click((await rows())[1]!);
    await waitFor(() => expect(heading('Atelier Fil')).toHaveFocus());
  });

  it('carte inconnue : le focus va sur le titre', async () => {
    show(source(two), '/cartes/inconnue');
    await title('Carte introuvable');
    await waitFor(() => expect(heading('Carte introuvable')).toHaveFocus());
  });

  it.each(['Toutes mes cartes', 'retour du téléphone'])(
    'au retour (%s), le focus revient sur la carte d’origine',
    async (way) => {
      const user = userEvent.setup();
      show(source(two));
      await user.click((await rows())[1]!);
      await title('Atelier Fil');
      await user.click(
        way === 'Toutes mes cartes' ? backLink() : screen.getByRole('button', { name: way }),
      );
      await waitFor(async () => expect((await rows())[1]).toHaveFocus());
    },
  );

  it('au retour : autant de cartes qu’avant, à la même hauteur', async () => {
    const user = userEvent.setup();
    let top = 0;
    vi.spyOn(document.documentElement, 'scrollTop', 'get').mockImplementation(() => top);
    vi.spyOn(document.documentElement, 'scrollTop', 'set').mockImplementation(
      (v) => void (top = v),
    );
    show(source(many(26)));
    await list();
    await user.click(more());
    top = 900;
    await user.click((await rows())[19]!);
    await title('Boutique 19');
    expect(top).toBe(0);
    await user.click(backLink());
    await waitFor(async () => expect((await rows())[19]).toHaveFocus());
    expect(await rows()).toHaveLength(20);
    expect(top).toBe(900);
  });

  it('une arrivée par la navigation ne déplace pas le focus', async () => {
    const user = userEvent.setup();
    show(source(two));
    await user.click((await rows())[1]!);
    await title('Atelier Fil');
    await user.click(screen.getByRole('button', { name: 'onglet Cartes' }));
    await title();
    expect((await rows())[1]).not.toHaveFocus();
  });

  it('« Charger plus » : reste sous le doigt, puis le focus passe à la première carte ajoutée', async () => {
    const user = userEvent.setup();
    show(source(many(26)));
    await list();
    await user.click(more());
    expect(more()).toHaveFocus();
    await user.click(more());
    expect(screen.queryByRole('button', { name: 'Charger plus' })).not.toBeInTheDocument();
    await waitFor(async () => expect((await rows())[20]).toHaveFocus());
  });
});

describe('titre du document', () => {
  it('liste, détail, puis titre rendu en quittant', async () => {
    const user = userEvent.setup();
    const view = show(source([card(), card({ id: 'c2', shopName: 'Atelier Fil', stamps: 1 })]));
    await list();
    expect(document.title).toBe(`Mes cartes de fidélité – ${BRAND_NAME}`);
    await user.click((await rows())[1]!);
    await title('Atelier Fil');
    expect(document.title).toBe(`Atelier Fil – ${BRAND_NAME}`);
    view.unmount();
    expect(document.title).toBe(BRAND_NAME);
  });

  it('production', async () => {
    show(null);
    await title('Vos cartes de fidélité arrivent bientôt');
    expect(document.title).toBe(`Cartes de fidélité – ${BRAND_NAME}`);
  });
});

describe('gardes', () => {
  it('ouvert hors ligne : la lecture locale aboutit quand même', async () => {
    // Directement dans le gestionnaire de requêtes : un événement émis avant son montage se perd.
    onlineManager.setOnline(false);
    try {
      const load = vi.fn(() => Promise.resolve([card()]));
      show({ load });
      expect(await screen.findByRole('article')).toBeInTheDocument();
      expect(load).toHaveBeenCalled();
    } finally {
      onlineManager.setOnline(true);
    }
  });

  it('sans nouveau passage, aucun tampon ne s’anime', async () => {
    show(source([card()]));
    await screen.findByRole('article');
    expect(document.querySelector('[data-new]')).toBeNull();
  });

  it('plus de tampons que de cases : la carte s’arrête à l’objectif', async () => {
    show(source([card({ stamps: 20 })]));
    const article = await screen.findByRole('article');
    expect(article).toHaveTextContent('10 tampons sur 10');
    expect(article.querySelectorAll('[data-stamp="filled"]')).toHaveLength(10);
  });
});
