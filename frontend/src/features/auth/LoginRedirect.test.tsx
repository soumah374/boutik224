import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

beforeEach(() => server.use(...referentialHandlers));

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
