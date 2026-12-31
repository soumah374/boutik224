import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, server } from '../../test/server';
import { renderApp } from '../../test/render';

describe('Consentements', () => {
  it('propose le consentement marketing désactivé par défaut, sans date', async () => {
    renderApp('/profil', { withSession: true });
    const toggle = await screen.findByRole('switch', { name: /communications/i });
    expect(toggle).not.toBeChecked();
    expect(screen.getByText('Jamais modifié')).toBeInTheDocument();
  });

  it("envoie un booléen strict, n'affiche le nouvel état qu'après confirmation et montre la date", async () => {
    let body: unknown;
    server.use(
      http.patch(`${API}/api/v1/me/consents/`, async ({ request }) => {
        body = await request.json();
        await delay(150);
        return HttpResponse.json({ marketing: true, marketing_updated_at: '2026-12-21T10:30:00Z' });
      }),
    );
    renderApp('/profil', { withSession: true });
    const toggle = await screen.findByRole('switch', { name: /communications/i });
    await userEvent.setup().click(toggle);
    // Pas de mise à jour optimiste : l'interrupteur est bloqué et garde l'ancienne valeur.
    expect(toggle).toBeDisabled();
    expect(toggle).not.toBeChecked();
    await waitFor(() => expect(toggle).toBeChecked());
    expect(toggle).toBeEnabled();
    expect(body).toStrictEqual({ marketing: true });
    expect(screen.getByText(/Dernier changement : 21 décembre 2026/)).toBeInTheDocument();
  });

  it("laisse l'interrupteur inchangé et affiche l'erreur si l'enregistrement échoue", async () => {
    server.use(
      http.patch(`${API}/api/v1/me/consents/`, () =>
        HttpResponse.json(apiError('validation_error', 'Données invalides.'), { status: 400 }),
      ),
    );
    renderApp('/profil', { withSession: true });
    const toggle = await screen.findByRole('switch', { name: /communications/i });
    await userEvent.setup().click(toggle);
    expect(await screen.findByText(/Certaines informations sont incorrectes/)).toBeInTheDocument();
    expect(toggle).not.toBeChecked();
    expect(toggle).toBeEnabled();
  });

  it('retire le consentement avec false', async () => {
    let body: unknown;
    server.use(
      http.get(`${API}/api/v1/me/consents/`, () =>
        HttpResponse.json({ marketing: true, marketing_updated_at: '2026-12-21T10:30:00Z' }),
      ),
      http.patch(`${API}/api/v1/me/consents/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({
          marketing: false,
          marketing_updated_at: '2026-12-22T08:00:00Z',
        });
      }),
    );
    renderApp('/profil', { withSession: true });
    const toggle = await screen.findByRole('switch', { name: /communications/i });
    expect(toggle).toBeChecked();
    await userEvent.setup().click(toggle);
    await waitFor(() => expect(toggle).not.toBeChecked());
    expect(body).toStrictEqual({ marketing: false });
  });

  it('propose de réessayer si les consentements ne se chargent pas', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/me/consents/`, () => {
        calls++;
        return calls < 2
          ? HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 })
          : HttpResponse.json({ marketing: false, marketing_updated_at: null });
      }),
    );
    renderApp('/profil', { withSession: true });
    const retry = await screen.findByRole('button', { name: 'Réessayer les consentements' });
    await userEvent.setup().click(retry);
    expect(await screen.findByRole('switch', { name: /communications/i })).toBeInTheDocument();
  });

  it('est accessible', async () => {
    const { container } = renderApp('/profil', { withSession: true });
    await screen.findByRole('switch', { name: /communications/i });
    // La vitrine est lue après le profil : attendue avant l'analyse.
    await screen.findByRole('link', { name: 'Présenter mon activité' });
    expect(await axe(container)).toHaveNoViolations();
  });
});
