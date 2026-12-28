import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, exampleTokens, server, exampleOtp } from '../../test/server';
import { renderApp } from '../../test/render';

const PHONE = '622 12 34 56';
const HAVE_CODE = 'J’ai un code de l’équipe';

function countOtp(response: () => Response = accepted) {
  const calls = { otp: 0 };
  server.use(
    http.post(`${API}/api/v1/auth/otp/`, () => {
      calls.otp++;
      return response();
    }),
  );
  return calls;
}

function accepted() {
  return HttpResponse.json(exampleOtp, { status: 202 });
}

/** Demande de SMS qui reste en attente jusqu'à `release()`. */
function slowOtp(response: () => Response) {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  server.use(
    http.post(`${API}/api/v1/auth/otp/`, async () => {
      await gate;
      return response();
    }),
  );
  return () => release();
}

async function start(phone = PHONE) {
  const view = renderApp('/connexion');
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), phone);
  return { ...view, user };
}

async function directStep() {
  const view = await start();
  await view.user.click(screen.getByRole('button', { name: HAVE_CODE }));
  const input = await screen.findByLabelText('Code donné par l’équipe');
  return { ...view, input };
}

/** Demande un SMS puis passe à la saisie directe avant la réponse. */
async function leaveWhilePending(response: () => Response) {
  const release = slowOtp(response);
  const view = await start();
  await view.user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  await view.user.click(screen.getByRole('button', { name: HAVE_CODE }));
  await screen.findByLabelText('Code donné par l’équipe');
  return { ...view, release };
}

describe('Réponse tardive de la demande de SMS', () => {
  it('signale la demande en cours, puis que le SMS a été demandé (202)', async () => {
    const { release } = await leaveWhilePending(accepted);
    expect(screen.getByText(/est encore en cours/)).toHaveTextContent(PHONE);
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent(
      `Le SMS pour le +224 ${PHONE} a été demandé.`,
    );
    expect(screen.queryByText(/est encore en cours/)).not.toBeInTheDocument();
  });

  it.each([
    ['503', () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 })],
    ['réseau', () => HttpResponse.error()],
  ])('après un échec %s, dit qu’un SMS reçu ne servira pas', async (_label, response) => {
    const { release } = await leaveWhilePending(response);
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'n’a pas abouti. Si un SMS arrive, son code ne marchera pas',
    );
    expect(screen.queryByText(/a été demandé/)).not.toBeInTheDocument();
  });

  it('après un refus (429), le dit sans alarmer', async () => {
    const { release } = await leaveWhilePending(() =>
      HttpResponse.json(apiError('rate_limited', 'x'), { status: 429 }),
    );
    release();
    expect(await screen.findByText(/a été refusée/)).toHaveAttribute('role', 'status');
  });

  it('garde l’avertissement, avec l’ancien numéro, après un changement de numéro', async () => {
    const { release, user } = await leaveWhilePending(accepted);
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    await user.type(await screen.findByLabelText('Numéro de téléphone'), '655 00 00 01');
    await user.click(screen.getByRole('button', { name: HAVE_CODE }));
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent(PHONE);
  });

  it('suit la demande même si le numéro a été modifié pendant l’envoi', async () => {
    const release = slowOtp(accepted);
    const { user } = await start();
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    await user.type(screen.getByLabelText('Numéro de téléphone'), '7');
    await user.click(screen.getByRole('button', { name: HAVE_CODE }));
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent(PHONE);
  });
});

describe('Messages et contrôles de la saisie', () => {
  it('503 à la vérification : parle de vérification, pas d’envoi', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('otp_unavailable', 'Vérification impossible.'), { status: 503 }),
      ),
    );
    const { user, input } = await directStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(
      'La vérification est momentanément impossible. Gardez votre code',
    );
    expect(alert).not.toHaveTextContent('envoi');
  });

  it.each(['abc', '12', '622 12 34'])('refuse « %s » dès l’étape du numéro', async (phone) => {
    const calls = countOtp();
    const { user } = await start(phone);
    await user.click(screen.getByRole('button', { name: HAVE_CODE }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Numéro invalide');
    expect(screen.queryByLabelText('Code donné par l’équipe')).not.toBeInTheDocument();
    expect(calls.otp).toBe(0);
  });

  it.each(['622123456', '+224 622 12 34 56', '00224 (622) 12-34.56'])(
    'accepte la forme « %s »',
    async (phone) => {
      const { user } = await start(phone);
      await user.click(screen.getByRole('button', { name: HAVE_CODE }));
      expect(await screen.findByLabelText('Code donné par l’équipe')).toBeInTheDocument();
    },
  );

  it('rattache le refus du numéro (400) au numéro, pas au champ du code', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('validation_error', 'x', { phone: ['Numéro refusé.'] }), {
          status: 400,
        }),
      ),
    );
    const { user, input } = await directStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Numéro refusé.');
    expect(input).not.toHaveAttribute('aria-invalid');
    expect(screen.getByRole('button', { name: 'Changer de numéro' })).toHaveAccessibleDescription(
      /Numéro refusé\./,
    );
  });

  it('annonce l’invitation à utiliser le code de l’équipe', async () => {
    countOtp(() => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 }));
    const { user } = await start();
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    const hint = await screen.findByText(/Si l’équipe Boutik224/);
    expect(hint).toHaveAttribute('aria-live', 'polite');
  });

  it('empêche de changer de numéro pendant la vérification', async () => {
    // La réponse attend la fin des contrôles : une durée fixe échouait sur une machine chargée.
    let answer = () => {};
    const checked = new Promise<void>((resolve) => (answer = resolve));
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, async () => {
        await checked;
        return HttpResponse.json(exampleTokens);
      }),
    );
    const { user, input } = await directStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(screen.getByRole('button', { name: 'Changer de numéro' })).toBeDisabled();
    await user.type(input, '{Backspace}');
    expect(screen.getByRole('button', { name: 'Changer de numéro' })).toBeDisabled();
    answer();
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
  });
});
