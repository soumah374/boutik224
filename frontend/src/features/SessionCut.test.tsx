import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../i18n';
import { fakeClocks } from '../test/clocks';
import { memoryStorage, renderApp } from '../test/render';
import { API, exampleProfile, server } from '../test/server';
import { referentialHandlers } from '../test/shopMocks';

/**
 * Rechargement d'un écran, refresh coupé. Passé le délai de grâce, on ne propose jamais un
 * « Réessayer » qui déconnecte ; avant, « Réessayer » renvoie le jeton et garde la session (FE-014).
 */
afterEach(() => vi.restoreAllMocks());

function cutRefresh(route: string, onSend: () => void = () => undefined) {
  const sent: unknown[] = [];
  // Publics : ils répondent même quand la session ne peut plus être renouvelée.
  server.use(
    ...referentialHandlers,
    http.post(`${API}/api/v1/auth/refresh/`, async ({ request }) => {
      sent.push(await request.json());
      onSend();
      return HttpResponse.error();
    }),
  );
  const view = renderApp(route, {
    storage: memoryStorage({ 'boutik224.refresh': 'r0' }),
    sleep: async () => undefined,
  });
  return { ...view, sent };
}

describe.each([
  ['/profil', 3],
  ['/vitrine', 1],
  ['/vitrine/nouvelle', 1],
  ['/vitrine/modifier', 1],
  ['/vitrine/photos', 1],
  ['/vitrine/realisations', 1],
])('refresh coupé sur %s', (route, buttons) => {
  it('après le délai : se reconnecter, sans renvoyer le jeton', async () => {
    const clocks = fakeClocks();
    const { sent, container } = cutRefresh(route, () => clocks.advance(60_000));
    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: 'Se reconnecter' })).toHaveLength(buttons),
    );
    for (const alert of screen.getAllByRole('alert')) {
      expect(alert).toHaveTextContent(/reconnecter/);
      expect(alert).not.toHaveTextContent(/réessayez/i);
    }
    expect(screen.queryByRole('button', { name: /Réessayer/ })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.click(screen.getAllByRole('button', { name: 'Se reconnecter' })[0]!);
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
    expect(sent).toEqual([{ refresh: 'r0' }]);
  });
});

describe.each([
  ['/profil', 3],
  ['/vitrine', 1],
])('refresh coupé sur %s, dans le délai', (route, buttons) => {
  it('invite à réessayer tout de suite, sans proposer de se reconnecter', async () => {
    const { sent, container } = cutRefresh(route);
    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: /Réessayer/ })).toHaveLength(buttons),
    );
    for (const alert of screen.getAllByRole('alert'))
      expect(alert).toHaveTextContent(/Réessayez tout de suite/);
    expect(screen.queryByRole('button', { name: 'Se reconnecter' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
    expect(sent).toEqual(Array(3).fill({ refresh: 'r0' }));
  });
});

it('réseau revenu : « Réessayer » reprend la session sans nouveau code', async () => {
  let online = false;
  server.use(
    http.post(`${API}/api/v1/auth/refresh/`, () =>
      online
        ? HttpResponse.json({
            access: 'access-2',
            refresh: 'r1',
            access_expires_in: 900,
            refresh_expires_in: 2592000,
          })
        : HttpResponse.error(),
    ),
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)),
  );
  renderApp('/profil', {
    storage: memoryStorage({ 'boutik224.refresh': 'r0' }),
    sleep: async () => undefined,
  });
  await waitFor(() => expect(screen.getAllByRole('button', { name: /Réessayer/ })).toHaveLength(3));
  const retry = screen.getAllByRole('button', { name: /Réessayer/ });
  online = true;
  // Chaque section du profil a son bouton ; l'ordre d'affichage n'importe pas ici.
  for (const button of retry) await userEvent.click(button);
  expect(
    await screen.findByRole('heading', { name: exampleProfile.full_name }),
  ).toBeInTheDocument();
});
