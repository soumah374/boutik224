import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../i18n';
import { memoryStorage, renderApp } from '../test/render';
import { API, server } from '../test/server';
import { referentialHandlers } from '../test/shopMocks';

/** Rechargement d'un écran, refresh coupé : on ne propose jamais un « Réessayer » qui déconnecte. */
function cutRefresh(route: string) {
  const sent: unknown[] = [];
  // Publics : ils répondent même quand la session ne peut plus être renouvelée.
  server.use(
    ...referentialHandlers,
    http.post(`${API}/api/v1/auth/refresh/`, async ({ request }) => {
      sent.push(await request.json());
      return HttpResponse.error();
    }),
  );
  const view = renderApp(route, { storage: memoryStorage({ 'boutik224.refresh': 'r0' }) });
  return { ...view, sent };
}

describe.each([
  ['/profil', 3],
  ['/vitrine', 1],
  ['/vitrine/nouvelle', 1],
  ['/vitrine/modifier', 1],
  ['/vitrine/photos', 1],
])('refresh coupé sur %s', (route, buttons) => {
  it('dit qu’il faut se reconnecter, puis mène à la connexion sans renvoyer le jeton', async () => {
    const { sent, container } = cutRefresh(route);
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
