/**
 * FE-016 : le code de la page demandée n'est pas encore arrivé. L'appui est signalé, le contenu
 * n'est jamais vide, et une fin de session ne remplace pas la page demandée.
 */
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../i18n';
import { renderApp } from '../test/render';
import { API, exampleProfile, server } from '../test/server';
import { referentialHandlers } from '../test/shopMocks';

/** Pages dont le code n'arrive que quand le test le décide. */
const chunks = vi.hoisted(() => {
  const gate = () => {
    let arrive = () => {};
    const arrived = new Promise<void>((resolve) => (arrive = resolve));
    return { arrived, arrive: () => arrive() };
  };
  return { cards: gate(), photos: gate(), shop: gate() };
});
vi.mock('../features/loyalty/CardsPage', async () => {
  await chunks.cards.arrived;
  return { default: () => <h1>Cartes arrivées</h1> };
});
vi.mock('../features/shop-photos/ShopPhotosPage', async () => {
  await chunks.photos.arrived;
  return { default: () => <h1>Photos arrivées</h1> };
});
vi.mock('../features/shop/ShopPage', async () => {
  await chunks.shop.arrived;
  return { default: () => <h1>Ma vitrine arrivée</h1> };
});
// Code introuvable : réseau coupé, ou nouvelle version déployée.
vi.mock('../features/shop-public/PublicShopPage', () => {
  throw new Error('Failed to fetch dynamically imported module');
});

const OPENING = 'Ouverture de la page…';
const PRO = { ...exampleProfile, role: 'pro' };

beforeEach(() =>
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json(PRO)),
  ),
);

const nav = (name: string) => screen.getAllByRole('link', { name })[0]!;
const loading = () => screen.queryByRole('status', { name: 'Chargement…' });

async function signIn() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), '622 12 34 56');
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
  await user.click(screen.getByRole('button', { name: 'Se connecter' }));
}

// Les trois premiers tests attendent un code pas encore arrivé : l'ordre compte.
it('après la connexion, un squelette tient la place tant que la page suivante n’est pas là', async () => {
  const { services } = renderApp({ pathname: '/connexion', state: { from: '/vitrine/photos' } });
  await signIn();
  await waitFor(() => expect(services.tokens.hasSession()).toBe(true));
  await act(() => delay(100));
  expect(document.querySelector('#contenu')).not.toBeEmptyDOMElement();
  expect(loading()).toBeInTheDocument();
  await act(async () => chunks.photos.arrive());
  expect(await screen.findByRole('heading', { name: 'Photos arrivées' })).toBeInTheDocument();
});

it('après la connexion vers « Vitrines », le professionnel ne voit pas un écran vide', async () => {
  const { services } = renderApp({ pathname: '/connexion', state: { from: '/vitrines' } });
  await signIn();
  await waitFor(() => expect(services.tokens.hasSession()).toBe(true));
  // Le rôle arrive, puis « Vitrines » demande « Ma vitrine », pas encore chargée.
  await act(() => delay(300));
  expect(document.querySelector('#contenu')).not.toBeEmptyDOMElement();
  expect(loading()).toBeInTheDocument();
});

it('page pas encore chargée : l’appui est annoncé, l’écran reste, puis l’annonce s’efface', async () => {
  const user = userEvent.setup();
  const { container, back } = renderApp('/connexion');
  await screen.findByRole('heading', { name: 'Connexion' });
  await user.click(nav('Mes cartes'));
  expect(await screen.findByText(OPENING)).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  expect(screen.getByText(OPENING).closest('[aria-live="polite"]')).not.toBeNull();
  expect(await axe(container)).toHaveNoViolations();

  // Revenu avant l'arrivée du code : plus rien n'est attendu.
  await back();
  await waitFor(() => expect(screen.queryByText(OPENING)).not.toBeInTheDocument());

  await user.click(nav('Mes cartes'));
  expect(await screen.findByText(OPENING)).toBeInTheDocument();
  await act(async () => chunks.cards.arrive());
  expect(await screen.findByRole('heading', { name: 'Cartes arrivées' })).toBeInTheDocument();
  expect(screen.queryByText(OPENING)).not.toBeInTheDocument();
});

it('page déjà chargée : aucune annonce, même un instant', async () => {
  const user = userEvent.setup();
  renderApp('/connexion');
  await screen.findByRole('heading', { name: 'Connexion' });
  const announced: string[] = [];
  const observer = new MutationObserver(() => {
    if (document.body.textContent?.includes(OPENING)) announced.push(OPENING);
  });
  observer.observe(document.body, { subtree: true, childList: true, characterData: true });
  await user.click(nav('Mes cartes'));
  await screen.findByRole('heading', { name: 'Cartes arrivées' });
  await act(() => delay(300));
  observer.disconnect();
  expect(announced).toEqual([]);
});

it('code introuvable après un appui : message et « Réessayer », sans indicateur qui reste', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  const user = userEvent.setup();
  renderApp('/connexion');
  await screen.findByRole('heading', { name: 'Connexion' });
  await user.click(nav('Vitrine'));
  expect(await screen.findByRole('alert')).toHaveTextContent('Impossible d’afficher la page');
  expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
  await act(() => delay(300));
  expect(screen.queryByText(OPENING)).not.toBeInTheDocument();
  await user.click(nav('Mes cartes'));
  expect(await screen.findByRole('heading', { name: 'Cartes arrivées' })).toBeInTheDocument();
  vi.restoreAllMocks();
});
