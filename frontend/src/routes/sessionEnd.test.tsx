/**
 * FE-016 : la session se termine alors qu'une autre page est demandée et que son code n'est pas
 * encore arrivé.
 */
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import '../i18n';
import { renderApp } from '../test/render';
import { API, apiError, exampleProfile, server } from '../test/server';

const chunks = vi.hoisted(() => {
  const gate = () => {
    let arrive = () => {};
    const arrived = new Promise<void>((resolve) => (arrive = resolve));
    return { arrived, arrive: () => arrive() };
  };
  return { cards: gate(), shop: gate() };
});
vi.mock('../features/loyalty/CardsPage', async () => {
  await chunks.cards.arrived;
  return { default: () => <h1>Cartes arrivées</h1> };
});
vi.mock('../features/shop/ShopPage', async () => {
  await chunks.shop.arrived;
  return { default: () => <h1>Ma vitrine arrivée</h1> };
});

beforeEach(() =>
  server.use(
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
  ),
);

/** Profil affiché, réponse des consentements retenue : elle mettra fin à la session. */
async function openProfile() {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  server.use(
    http.get(`${API}/api/v1/me/consents/`, async () => {
      await gate;
      return HttpResponse.json(apiError('token_not_valid', 'x'), { status: 401 });
    }),
    http.post(`${API}/api/v1/auth/refresh/`, () =>
      HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 }),
    ),
  );
  const view = renderApp('/profil', { withSession: true });
  await screen.findByRole('heading', { name: 'Mariama Diallo' });
  const endSession = async () => {
    release();
    await waitFor(() => expect(view.services.tokens.hasSession()).toBe(false));
    await act(() => delay(50));
  };
  return { ...view, endSession, user: userEvent.setup() };
}

it('page publique demandée : elle s’affiche, pas la connexion', async () => {
  const { user, endSession } = await openProfile();
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await endSession();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
  await act(async () => chunks.cards.arrive());
  expect(await screen.findByRole('heading', { name: 'Cartes arrivées' })).toBeInTheDocument();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
});

it('page protégée demandée : la connexion, puis retour à cette page-là', async () => {
  const { user, endSession } = await openProfile();
  await user.click(screen.getByRole('link', { name: 'Ma vitrine' }));
  await endSession();
  expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('Votre session a expiré');
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/connexion$/);
  expect(screen.queryByRole('heading', { name: 'Ma vitrine arrivée' })).not.toBeInTheDocument();

  await user.type(screen.getByLabelText('Numéro de téléphone'), '622 12 34 56');
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
  await user.click(screen.getByRole('button', { name: 'Se connecter' }));
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  await act(async () => chunks.shop.arrive());
  expect(await screen.findByRole('heading', { name: 'Ma vitrine arrivée' })).toBeInTheDocument();
});
