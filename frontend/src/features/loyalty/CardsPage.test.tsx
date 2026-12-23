import { onlineManager } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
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

const title = (name = 'Mes cartes') => screen.findByRole('heading', { level: 1, name });
const patterns = () => document.querySelectorAll('svg pattern');
function goOffline() {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
  act(() => void window.dispatchEvent(new Event('offline')));
}
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

describe('liste des cartes', () => {
  const cards = [
    card(),
    card({ id: 'c2', shopName: 'Atelier Fil', trade: 'couture', stamps: 5, total: 5 }),
    card({ id: 'c3', shopName: 'Garage Barry', trade: 'mecanique-moto', stamps: 3, total: 12 }),
  ];

  it('la carte la plus avancée en grand, les autres en liste, un seul motif', async () => {
    const { container } = show(source(cards));
    await title();
    const featured = await screen.findByRole('article', { name: 'Atelier Fil' });
    expect(featured).toHaveTextContent('5 sur 5 tampons');
    expect(featured).toHaveTextContent('Récompense disponible');
    expect(screen.getAllByRole('article')).toHaveLength(1);
    const others = screen.getByRole('list', { name: 'Mes autres cartes' });
    const rows = within(others).getAllByRole('link');
    expect(rows.map((r) => r.getAttribute('href'))).toEqual(['/cartes/c1', '/cartes/c3']);
    expect(rows[0]).toHaveTextContent('Salon Fanta');
    expect(rows[0]).toHaveTextContent('Taouyah');
    expect(rows[0]).toHaveTextContent('6 sur 10 tampons');
    expect(rows[0]).toHaveTextContent('Encore 4 tampons');
    expect(rows[1]).toHaveTextContent('3 sur 12 tampons');
    expect(patterns()).toHaveLength(1);
    // Une seule récompense : la carte en grand le dit déjà, pas de résumé au-dessus.
    expect(screen.queryByText(/^\d+ récompenses? disponibles?$/)).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('au clavier : la carte mise en avant, puis les autres', async () => {
    const user = userEvent.setup();
    show(source(cards));
    await screen.findByRole('article');
    await user.tab();
    expect(screen.getByRole('link', { name: 'Voir la carte Atelier Fil' })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole('link', { name: /Salon Fanta/ })).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(await title('Salon Fanta')).toBeInTheDocument();
  });

  it('deux récompenses : la seconde est dite dans sa ligne, avec un mot', async () => {
    show(source([card({ stamps: 10 }), card({ id: 'c2', shopName: 'Atelier', stamps: 10 })]));
    const list = await screen.findByRole('list', { name: 'Mes autres cartes' });
    expect(within(list).getByRole('link')).toHaveTextContent('Récompense disponible');
    expect(screen.getByText('2 récompenses disponibles')).toBeInTheDocument();
  });

  it('une seule carte : pas de liste vide', async () => {
    show(source([card()]));
    await screen.findByRole('article', { name: 'Salon Fanta' });
    expect(screen.queryByRole('list', { name: 'Mes autres cartes' })).not.toBeInTheDocument();
    expect(screen.queryByText(/récompense disponible/i)).not.toBeInTheDocument();
  });

  it('nombreuses cartes : par dix, puis « Charger plus »', async () => {
    const many = Array.from({ length: 26 }, (_, i) =>
      card({ id: `c${i}`, shopName: `Boutique ${i}` }),
    );
    const user = userEvent.setup();
    show(source(many));
    const list = await screen.findByRole('list', { name: 'Mes autres cartes' });
    expect(within(list).getAllByRole('link')).toHaveLength(10);
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    expect(within(list).getAllByRole('link')).toHaveLength(20);
    await user.click(screen.getByRole('button', { name: 'Charger plus' }));
    expect(within(list).getAllByRole('link')).toHaveLength(25);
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
    expect(screen.getByRole('article')).toHaveTextContent('6 sur 10 tampons');
    expect(screen.getByText('Coiffure · Taouyah')).toBeInTheDocument();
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

  it('données signalées, programmes de 5, 10 et 12 tampons, sans session ni appel', async () => {
    const { container, storage } = renderApp('/cartes');
    await title();
    expect(await screen.findByText('Données de démonstration')).toBeInTheDocument();
    await screen.findByRole('article');
    for (const total of [5, 10, 12])
      expect(container).toHaveTextContent(new RegExp(`\\d+ sur ${total} tampons`));
    expect(patterns()).toHaveLength(1);
    await waitFor(() => expect(screen.getByRole('banner').querySelector('pattern')).toBeNull());
    expect(storage.length).toBe(0);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('l’onglet « Mes cartes » reste actif dans le détail', async () => {
    renderApp('/cartes');
    const row = (await screen.findByRole('list', { name: 'Mes autres cartes' })).querySelector(
      'a',
    )!;
    await userEvent.click(row);
    await screen.findByRole('link', { name: 'Toutes mes cartes' });
    expect(within(nav()).getByRole('link', { name: 'Mes cartes' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });
});

const many = (count: number) =>
  Array.from({ length: count }, (_, i) => card({ id: `c${i}`, shopName: `Boutique ${i}` }));
const others = () => screen.findByRole('list', { name: 'Mes autres cartes' });
const rows = async () => within(await others()).getAllByRole('link');
const heading = (name: string) => screen.getByRole('heading', { level: 1, name });
const more = () => screen.getByRole('button', { name: 'Charger plus' });
const backLink = () => screen.getByRole('link', { name: 'Toutes mes cartes' });

describe('focus, annonce et place gardée', () => {
  const two = [card({ stamps: 9 }), card({ id: 'c2', shopName: 'Atelier Fil', stamps: 1 })];

  it('à l’ouverture du détail, le focus va sur le nom de la boutique', async () => {
    const user = userEvent.setup();
    show(source(two));
    await user.click((await rows())[0]!);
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
      await user.click((await rows())[0]!);
      await title('Atelier Fil');
      await user.click(
        way === 'Toutes mes cartes' ? backLink() : screen.getByRole('button', { name: way }),
      );
      await waitFor(async () => expect((await rows())[0]).toHaveFocus());
    },
  );

  it('depuis la grande carte, le focus revient sur « Voir la carte »', async () => {
    const user = userEvent.setup();
    show(source(two));
    await user.click(await screen.findByRole('link', { name: 'Voir la carte Salon Fanta' }));
    await title('Salon Fanta');
    await user.click(backLink());
    await waitFor(() =>
      expect(screen.getByRole('link', { name: 'Voir la carte Salon Fanta' })).toHaveFocus(),
    );
  });

  it('au retour : autant de cartes qu’avant, à la même hauteur', async () => {
    const user = userEvent.setup();
    let top = 0;
    vi.spyOn(document.documentElement, 'scrollTop', 'get').mockImplementation(() => top);
    vi.spyOn(document.documentElement, 'scrollTop', 'set').mockImplementation(
      (v) => void (top = v),
    );
    show(source(many(26)));
    await others();
    await user.click(more());
    top = 900;
    await user.click((await rows())[19]!);
    await title('Boutique 20');
    expect(top).toBe(0);
    await user.click(backLink());
    await waitFor(async () => expect((await rows())[19]).toHaveFocus());
    expect(await rows()).toHaveLength(20);
    expect(top).toBe(900);
  });

  it('une arrivée par la navigation ne déplace pas le focus', async () => {
    const user = userEvent.setup();
    show(source(two));
    await user.click((await rows())[0]!);
    await title('Atelier Fil');
    await user.click(screen.getByRole('button', { name: 'onglet Cartes' }));
    await title();
    expect((await rows())[0]).not.toHaveFocus();
  });

  it('« Charger plus » : reste sous le doigt, puis le focus passe à la première carte ajoutée', async () => {
    const user = userEvent.setup();
    show(source(many(26)));
    await others();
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
    await others();
    expect(document.title).toBe(`Mes cartes – ${BRAND_NAME}`);
    await user.click((await rows())[0]!);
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

  it('plus de tampons que de cases : la ligne s’arrête à l’objectif', async () => {
    // La plus « débordante » est mise en avant : c'est l'autre qui se lit en ligne.
    show(source([card({ stamps: 20 }), card({ id: 'c2', shopName: 'Atelier', stamps: 14 })]));
    const [row] = await rows();
    expect(row).toHaveTextContent('10 sur 10 tampons');
    expect(row!.querySelectorAll('[data-filled="true"]')).toHaveLength(10);
  });
});
