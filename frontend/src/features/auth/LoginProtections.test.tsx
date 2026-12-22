import { screen } from '@testing-library/react';
import { onlineManager } from '@tanstack/react-query';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import '../../i18n';
import { API, apiError, exampleTokens, server } from '../../test/server';
import { renderApp } from '../../test/render';

const PHONE = '622 12 34 56';

async function toSmsCodeStep() {
  renderApp('/connexion');
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  const input = await screen.findByLabelText('Code reçu par SMS');
  return { user, input };
}

afterEach(() => onlineManager.setOnline(true));

describe('Protections de l’écran de connexion', () => {
  it('vérification hors ligne : erreur immédiate, aucun envoi différé', async () => {
    const { user, input } = await toSmsCodeStep();
    let calls = 0;
    onlineManager.setOnline(false);
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () => {
        calls++;
        return HttpResponse.error();
      }),
    );
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Pas de connexion');
    onlineManager.setOnline(true);
    await delay(50);
    expect(calls).toBe(1);
  });

  it('un renvoi efface l’erreur de vérification précédente', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('invalid_otp', 'x'), { status: 401 }),
      ),
    );
    const { user, input } = await toSmsCodeStep();
    await user.type(input, '000000');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    await screen.findByRole('alert');
    await user.click(screen.getByRole('button', { name: 'Renvoyer le code' }));
    await screen.findByText('Un nouveau code a été envoyé.');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('ne propose pas le code de l’équipe quand le numéro est refusé (400)', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () =>
        HttpResponse.json(apiError('validation_error', 'x', { phone: ['Numéro refusé.'] }), {
          status: 400,
        }),
      ),
    );
    renderApp('/connexion');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Numéro refusé.');
    expect(screen.queryByText(/Si l’équipe Boutik224/)).not.toBeInTheDocument();
  });

  it('désactive le renvoi pendant l’envoi', async () => {
    const { user } = await toSmsCodeStep();
    let calls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, async () => {
        calls++;
        await delay(200);
        return HttpResponse.json({ expires_in: 300 }, { status: 202 });
      }),
    );
    const button = screen.getByRole('button', { name: 'Renvoyer le code' });
    await user.click(button);
    expect(button).toBeDisabled();
    await user.click(button);
    await screen.findByText('Un nouveau code a été envoyé.');
    expect(calls).toBe(1);
  });

  it('désactive la connexion pendant la vérification', async () => {
    let calls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, async () => {
        calls++;
        await delay(200);
        return HttpResponse.json(exampleTokens);
      }),
    );
    const { user, input } = await toSmsCodeStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    const button = screen.getByRole('button', { name: 'Connexion…' });
    expect(button).toBeDisabled();
    await user.click(button);
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    expect(calls).toBe(1);
  });

  it('avertit aussi sur le parcours SMS qu’un nouveau code annule le précédent', async () => {
    await toSmsCodeStep();
    expect(screen.getByRole('button', { name: 'Renvoyer le code' })).toHaveAccessibleDescription(
      /annule le code que vous avez déjà reçu/,
    );
  });
});
