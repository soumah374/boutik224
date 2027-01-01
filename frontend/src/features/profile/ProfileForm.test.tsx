import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { renderApp } from '../../test/render';

describe('Profil - modification', () => {
  it('affiche le numéro masqué sans champ pour le modifier', async () => {
    renderApp('/profil', { withSession: true });
    expect(await screen.findByText('+224 ******56')).toBeInTheDocument();
    // Seuls les champs de saisie : « Automatique (réglage du téléphone) » parle aussi du téléphone.
    expect(screen.queryByRole('textbox', { name: /téléphone/i })).not.toBeInTheDocument();
  });

  it('préremplit le formulaire et envoie uniquement full_name et language', async () => {
    let body: unknown;
    server.use(
      http.patch(`${API}/api/v1/me/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ ...exampleProfile, full_name: 'Mariama Camara' });
      }),
    );
    renderApp('/profil', { withSession: true });
    const user = userEvent.setup();
    const name = await screen.findByLabelText('Nom affiché');
    expect(name).toHaveValue('Mariama Diallo');
    expect(screen.getByLabelText('Langue')).toHaveValue('fr');
    await user.clear(name);
    await user.type(name, 'Mariama Camara');
    await user.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByRole('status', { name: 'Profil enregistré' })).toBeInTheDocument();
    expect(body).toEqual({ full_name: 'Mariama Camara', language: 'fr' });
    expect(await screen.findByRole('heading', { name: 'Mariama Camara' })).toBeInTheDocument();
  });

  it('affiche les erreurs 400 sous chaque champ concerné', async () => {
    server.use(
      http.patch(`${API}/api/v1/me/`, () =>
        HttpResponse.json(
          apiError('validation_error', 'Données invalides.', {
            full_name: ['Ce nom est trop long.'],
            language: ['Langue non prise en charge.'],
          }),
          { status: 400 },
        ),
      ),
    );
    renderApp('/profil', { withSession: true });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Enregistrer' }));
    const name = await screen.findByLabelText('Nom affiché');
    expect(name).toHaveAccessibleDescription('Ce nom est trop long.');
    expect(name).toBeInvalid();
    expect(screen.getByLabelText('Langue')).toHaveAccessibleDescription(
      'Langue non prise en charge.',
    );
  });

  it('refuse un nom de plus de 100 caractères sans appeler le serveur', async () => {
    let calls = 0;
    server.use(
      http.patch(`${API}/api/v1/me/`, () => {
        calls++;
        return HttpResponse.json(exampleProfile);
      }),
    );
    renderApp('/profil', { withSession: true });
    const user = userEvent.setup();
    const name = await screen.findByLabelText('Nom affiché');
    await user.clear(name);
    await user.click(name);
    await user.paste('a'.repeat(101));
    await user.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByText('Le nom compte 100 caractères au maximum.')).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  it('affiche un message général pour une erreur serveur ou un réseau coupé', async () => {
    server.use(http.patch(`${API}/api/v1/me/`, () => HttpResponse.error()));
    renderApp('/profil', { withSession: true });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Pas de connexion');
  });

  it('est accessible', async () => {
    const { container } = renderApp('/profil', { withSession: true });
    await screen.findByLabelText('Nom affiché');
    // La vitrine est lue après le profil : attendue avant l'analyse.
    await screen.findByRole('link', { name: 'Présenter mon activité' });
    expect(await axe(container)).toHaveNoViolations();
  });
});
