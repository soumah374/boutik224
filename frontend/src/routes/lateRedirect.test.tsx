/**
 * FE-015 : une redirection décidée par une réponse tardive ne ramène pas en arrière quand la
 * personne a déjà demandé une autre page, dont le code n'est pas encore arrivé.
 */
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import '../i18n';
import { renderApp } from '../test/render';
import { API, exampleProfile, server } from '../test/server';
import { exampleShop, referentialHandlers } from '../test/shopMocks';

/** Deux pages dont le code n'arrive que quand le test le décide. */
const chunks = vi.hoisted(() => {
  const gate = () => {
    let arrive = () => {};
    const arrived = new Promise<void>((resolve) => (arrive = resolve));
    return { arrived, arrive: () => arrive() };
  };
  return { cards: gate(), home: gate(), shop: gate() };
});
vi.mock('../features/loyalty/CardsPage', async () => {
  await chunks.cards.arrived;
  return { default: () => <h1>Cartes arrivées</h1> };
});
vi.mock('../features/home/HomePage', async () => {
  await chunks.home.arrived;
  return { default: () => <h1>Accueil arrivé</h1> };
});

vi.mock('../features/shop-public/PublicShopPage', async () => {
  await chunks.shop.arrived;
  return { default: () => <h1>Vitrine arrivée</h1> };
});

/** Retient la réponse de `url` ; la donne sur appel, et attend qu'elle soit traitée. */
function held(url: string, body: object) {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  let answered = false;
  server.use(
    http.get(url, async () => {
      await gate;
      answered = true;
      return HttpResponse.json(body);
    }),
  );
  return async () => {
    release();
    await waitFor(() => expect(answered).toBe(true));
    await act(() => delay(50));
  };
}

const PRO = { ...exampleProfile, role: 'pro' };

beforeEach(() =>
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json(PRO)),
  ),
);

it('création de vitrine : la vitrine existante trouvée après le départ ne redirige pas', async () => {
  const answer = held(`${API}/api/v1/shops/mine/`, exampleShop);
  renderApp('/vitrine/nouvelle', { withSession: true });
  await screen.findByRole('heading', { name: 'Créer ma vitrine' });
  await userEvent.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await answer();
  await act(async () => chunks.cards.arrive());
  expect(await screen.findByRole('heading', { name: 'Cartes arrivées' })).toBeInTheDocument();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
});

it('« Vitrines » : le rôle connu après le départ ne redirige pas', async () => {
  const answer = held(`${API}/api/v1/me/`, PRO);
  renderApp('/vitrines', { withSession: true });
  await waitFor(() => expect(document.querySelector('main .skeleton')).not.toBeNull());
  await userEvent.click(screen.getAllByRole('link', { name: 'Accueil' })[0]!);
  await answer();
  await act(async () => chunks.home.arrive());
  expect(await screen.findByRole('heading', { name: 'Accueil arrivé' })).toBeInTheDocument();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/);
});

it('connexion : la session ouverte après le départ ne détourne pas la page demandée', async () => {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  server.use(
    http.post(`${API}/api/v1/auth/verify/`, async () => {
      await gate;
      return HttpResponse.json({ access: 'a', refresh: 'r' });
    }),
  );
  const user = userEvent.setup();
  const { services } = renderApp('/connexion');
  await user.type(await screen.findByLabelText('Numéro de téléphone'), '622 12 34 56');
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
  await user.click(screen.getByRole('button', { name: 'Se connecter' }));
  // La vitrine d'exemple : page dont le code n'est pas encore arrivé.
  await user.click(screen.getAllByRole('link', { name: 'Vitrine' })[0]!);
  release();
  await waitFor(() => expect(services.tokens.getRefresh()).toBe('r'));
  await act(() => delay(50));
  expect(screen.queryByLabelText('Code reçu par SMS')).not.toBeInTheDocument();
  await act(async () => chunks.shop.arrive());
  expect(await screen.findByRole('heading', { name: 'Vitrine arrivée' })).toBeInTheDocument();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/shops\/demo-aissatou$/);
});
