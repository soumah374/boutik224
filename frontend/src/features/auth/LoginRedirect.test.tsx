import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, exampleProfile, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

// Les écrans de vitrine sont réservés aux professionnels.
beforeEach(() =>
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
  ),
);

async function signIn() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), '622 12 34 56');
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
  await user.click(screen.getByRole('button', { name: 'Se connecter' }));
}

const noShop = http.get(`${API}/api/v1/shops/mine/`, () =>
  HttpResponse.json({ code: 'not_found', message: 'Aucune.', details: {} }, { status: 404 }),
);

it('un lien direct vers une page protégée y revient après la connexion', async () => {
  server.use(noShop);
  renderApp('/vitrine');
  await signIn();
  expect(
    await screen.findByRole('heading', { name: "Vous n'avez pas encore de vitrine" }),
  ).toBeInTheDocument();
});

it('connexion ouverte directement : le profil', async () => {
  renderApp('/connexion');
  await signIn();
  expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
});

/* Règle « chemins internes seulement » : `from` vient de l'historique, que rien ne garantit. */
it.each([
  'https://evil.example/x',
  '//evil.example',
  '/\\evil.example',
  '/\t/evil.example',
  '/\n/evil.example',
  'evil.example',
  '/connexion',
  '/connexion?x=1',
  42,
])('un retour qui n’est pas un chemin de l’application est ignoré : %j', async (from) => {
  renderApp({ pathname: '/connexion', state: { from } });
  await signIn();
  expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
});

it('le retour après connexion garde la requête et l’ancre', async () => {
  server.use(noShop);
  renderApp('/vitrine/nouvelle?origine=sms#haut');
  await signIn();
  expect(await screen.findByLabelText('Nom de la vitrine')).toBeInTheDocument();
  expect(screen.getByTestId('location')).toHaveTextContent('/vitrine/nouvelle?origine=sms#haut');
});

it('page de connexion quittée avant la réponse : connecté, sans changer d’adresse', async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  server.use(
    http.post(`${API}/api/v1/auth/verify/`, async () => {
      await held;
      return HttpResponse.json({ access: 'a', refresh: 'r' });
    }),
  );
  const { services } = renderApp('/connexion');
  await signIn();
  await userEvent.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  release();
  await waitFor(() => expect(services.tokens.getRefresh()).toBe('r'));
  await act(() => delay(50));
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
});

it.each([
  ['avant la réponse', true],
  ['après la réponse', false],
])(
  'connexion quittée puis retrouvée %s : jamais le formulaire une fois connecté',
  async (_name, backFirst) => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, async () => {
        await held;
        return HttpResponse.json({ access: 'a', refresh: 'r' });
      }),
    );
    const { services, back } = renderApp('/connexion');
    await signIn();
    await userEvent.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
    await screen.findByRole('heading', { name: /cartes de fidélité/ });
    if (backFirst) await back();
    release();
    await waitFor(() => expect(services.tokens.getRefresh()).toBe('r'));
    await act(() => delay(50));
    if (!backFirst) await back();
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/profil$/);
    expect(screen.queryByLabelText('Numéro de téléphone')).not.toBeInTheDocument();
  },
);

it('déjà connecté, la page de connexion mène au profil', async () => {
  renderApp('/connexion', { withSession: true });
  expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/profil$/);
});
