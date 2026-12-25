import { screen, waitFor } from '@testing-library/react';
import { onlineManager } from '@tanstack/react-query';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, exampleTokens, server } from '../../test/server';
import { renderApp } from '../../test/render';

const PHONE = '622 12 34 56';
const HAVE_CODE = 'J’ai déjà un code';
const RESEND = 'Recevoir un nouveau code par SMS';

/** Compte les appels aux deux endpoints et garde les corps envoyés à /auth/verify/. */
function spyApi(
  otp: () => Response = () => HttpResponse.json({ expires_in: 300 }, { status: 202 }),
) {
  const calls = { otp: 0, verify: [] as Record<string, string>[] };
  server.use(
    http.post(`${API}/api/v1/auth/otp/`, () => {
      calls.otp++;
      return otp();
    }),
    http.post(`${API}/api/v1/auth/verify/`, async ({ request }) => {
      calls.verify.push((await request.json()) as Record<string, string>);
      return HttpResponse.json(exampleTokens);
    }),
  );
  return calls;
}

async function toDirectCodeStep() {
  const view = renderApp('/connexion');
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
  await user.click(screen.getByRole('button', { name: HAVE_CODE }));
  const input = await screen.findByLabelText('Code à 6 chiffres');
  return { ...view, user, input };
}

async function confirmResend(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: RESEND }));
  await user.click(screen.getByRole('checkbox', { name: /annuler mon code/ }));
  await user.click(screen.getByRole('button', { name: 'Envoyer le nouveau code' }));
}

afterEach(() => onlineManager.setOnline(true));

describe('J’ai déjà un code : étape numéro', () => {
  it('propose l’action dès l’arrivée, sans violation axe', async () => {
    const { container } = renderApp('/connexion');
    expect(await screen.findByRole('button', { name: HAVE_CODE })).toBeEnabled();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('exige le numéro, l’annonce et donne le focus au champ', async () => {
    const calls = spyApi();
    renderApp('/connexion');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: HAVE_CODE }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Saisissez votre numéro de téléphone.',
    );
    const input = screen.getByLabelText('Numéro de téléphone');
    expect(input).toHaveFocus();
    expect(input).toHaveAccessibleDescription(/Saisissez votre numéro de téléphone\./);
    expect(screen.queryByLabelText('Code à 6 chiffres')).not.toBeInTheDocument();
    expect(calls.otp).toBe(0);
  });

  it('mène à la saisie du code sans appeler /auth/otp/ ni prétendre qu’un SMS est parti', async () => {
    const calls = spyApi();
    const { input, container } = await toDirectCodeStep();
    expect(input).toHaveFocus();
    expect(input).toHaveAccessibleDescription(
      new RegExp(`Saisissez le code reçu pour le \\+224 ${PHONE}`),
    );
    expect(screen.queryByText(/a été envoyé/)).not.toBeInTheDocument();
    expect(calls.otp).toBe(0);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('s’utilise au clavier', async () => {
    const calls = spyApi();
    renderApp('/connexion');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
    await user.tab();
    await user.tab();
    expect(screen.getByRole('button', { name: HAVE_CODE })).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(await screen.findByLabelText('Code à 6 chiffres')).toHaveFocus();
    await user.keyboard('048213{Enter}');
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
    expect(calls.otp).toBe(0);
  });

  const failures: [string, () => Response, string][] = [
    [
      '503',
      () => HttpResponse.json(apiError('otp_unavailable', 'Indisponible.'), { status: 503 }),
      'momentanément impossible',
    ],
    [
      '429',
      () =>
        HttpResponse.json(apiError('rate_limited', 'Trop', { retry_after: 600 }), { status: 429 }),
      'Réessayez dans 10 minutes',
    ],
    ['erreur réseau', () => HttpResponse.error(), 'Pas de connexion'],
  ];

  it.each(failures)(
    'reste proposée après %s, sans ressaisir le numéro, puis connecte',
    async (_label, otp, message) => {
      const calls = spyApi(otp);
      renderApp('/connexion');
      const user = userEvent.setup();
      await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
      await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
      expect(await screen.findByRole('alert')).toHaveTextContent(message);
      expect(screen.getByText(/Si l’équipe Boutik224 vous a donné un code/)).toBeInTheDocument();
      await user.click(screen.getByRole('button', { name: HAVE_CODE }));
      await user.type(await screen.findByLabelText('Code à 6 chiffres'), '048213');
      await user.click(screen.getByRole('button', { name: 'Se connecter' }));
      expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
      expect(calls.otp).toBe(1);
      expect(calls.verify).toEqual([expect.objectContaining({ phone: PHONE, code: '048213' })]);
    },
  );

  it('hors ligne : signale l’absence de réseau et n’envoie aucune demande différée', async () => {
    const calls = spyApi(() => HttpResponse.error());
    onlineManager.setOnline(false);
    renderApp('/connexion');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Pas de connexion');
    await user.click(screen.getByRole('button', { name: HAVE_CODE }));
    await screen.findByLabelText('Code à 6 chiffres');
    onlineManager.setOnline(true);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(calls.otp).toBe(1);
  });
});

describe('J’ai déjà un code : étape code', () => {
  it('prévient que demander un nouveau code annule celui déjà reçu', async () => {
    spyApi();
    await toDirectCodeStep();
    expect(screen.getByRole('button', { name: RESEND })).toHaveAccessibleDescription(
      /annule le code que vous avez déjà reçu/,
    );
  });

  it('confirme l’envoi quand la personne demande un nouveau code', async () => {
    const calls = spyApi();
    const { user } = await toDirectCodeStep();
    await confirmResend(user);
    expect(await screen.findByText('Un nouveau code a été envoyé.')).toHaveAttribute(
      'role',
      'status',
    );
    expect(calls.otp).toBe(1);
  });

  it('annonce l’échec d’un nouveau code', async () => {
    spyApi(() => HttpResponse.json(apiError('otp_unavailable', 'Indisponible.'), { status: 503 }));
    const { user } = await toDirectCodeStep();
    await confirmResend(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('momentanément impossible');
    expect(screen.queryByText('Un nouveau code a été envoyé.')).not.toBeInTheDocument();
  });

  it('affiche le même message qu’aujourd’hui pour un code faux ou expiré', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('invalid_otp', 'Code invalide ou expiré.'), { status: 401 }),
      ),
    );
    const { user, input } = await toDirectCodeStep();
    await user.type(input, '000000');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Code incorrect ou expiré');
    expect(input).toHaveAccessibleDescription(/Code incorrect ou expiré/);
  });

  it('montre le message du serveur si le numéro, jamais contrôlé, est invalide (400)', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(
          apiError('validation_error', 'Données invalides.', {
            phone: ['Numéro de téléphone invalide : 12'],
          }),
          { status: 400 },
        ),
      ),
    );
    const { user, input } = await toDirectCodeStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Numéro de téléphone invalide : 12');
  });

  it('« Changer de numéro » ramène au champ du numéro, avec le focus', async () => {
    const { user } = await toDirectCodeStep();
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    expect(await screen.findByLabelText('Numéro de téléphone')).toHaveFocus();
  });

  it('ne garde ni le numéro ni le code dans le stockage', async () => {
    spyApi();
    const { user, input, storage } = await toDirectCodeStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    await waitFor(() => expect(storage.length).toBe(3));
    const values = Array.from({ length: storage.length }, (_, i) =>
      storage.getItem(storage.key(i)!),
    ).join();
    expect(values).not.toContain('048213');
    expect(values).not.toContain(PHONE);
  });
});
