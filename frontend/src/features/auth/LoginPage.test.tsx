import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { skipSeconds } from '../../test/clocks';
import { API, apiError, server, exampleOtp } from '../../test/server';
import { renderApp } from '../../test/render';

async function askCode(phone = '622 12 34 56') {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), phone);
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  return user;
}

afterEach(() => vi.restoreAllMocks());

describe('Connexion par code SMS : étape numéro', () => {
  it('affiche un formulaire accessible, sans violation axe', async () => {
    const { container } = renderApp('/connexion');
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('dit que le compte est créé à la première connexion', async () => {
    renderApp('/connexion');
    expect(
      await screen.findByText('Première fois ? Votre compte est créé à la première connexion.'),
    ).toBeInTheDocument();
  });

  it('refuse un numéro vide sans appeler le serveur', async () => {
    let calls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () => {
        calls++;
        return HttpResponse.json(exampleOtp, { status: 202 });
      }),
    );
    renderApp('/connexion');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Recevoir le code' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Saisissez votre numéro de téléphone.',
    );
    expect(calls).toBe(0);
  });

  it('envoie le numéro tel que saisi puis passe à la saisie du code', async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(exampleOtp, { status: 202 });
      }),
    );
    renderApp('/connexion');
    await askCode('622 12 34 56');
    expect(await screen.findByLabelText('Code reçu par SMS')).toBeInTheDocument();
    expect(body).toEqual({ phone: '622 12 34 56' });
    expect(screen.getByText(/\+224 622 12 34 56/)).toBeInTheDocument();
  });

  it('montre le message du serveur pour un numéro invalide (400)', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () =>
        HttpResponse.json(
          apiError('validation_error', 'Données invalides.', {
            phone: ['Numéro de téléphone invalide : 12'],
          }),
          { status: 400 },
        ),
      ),
    );
    renderApp('/connexion');
    await askCode('111 11 11 11');
    expect(await screen.findByRole('alert')).toHaveTextContent('Numéro de téléphone invalide : 12');
    expect(screen.queryByLabelText('Code reçu par SMS')).not.toBeInTheDocument();
  });

  it("indique le temps d'attente quand le quota est dépassé (429)", async () => {
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () =>
        HttpResponse.json(apiError('rate_limited', 'Trop', { retry_after: 600 }), {
          status: 429,
          headers: { 'Retry-After': '600' },
        }),
      ),
    );
    renderApp('/connexion');
    await askCode();
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Trop de tentatives. Réessayez dans 10 minutes.',
    );
  });

  it("explique l'absence de réseau", async () => {
    server.use(http.post(`${API}/api/v1/auth/otp/`, () => HttpResponse.error()));
    renderApp('/connexion');
    await askCode();
    expect(await screen.findByRole('alert')).toHaveTextContent('Pas de connexion');
  });

  it('désactive le bouton pendant un envoi lent (pas de double envoi)', async () => {
    let calls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, async () => {
        calls++;
        await delay(150);
        return HttpResponse.json(exampleOtp, { status: 202 });
      }),
    );
    renderApp('/connexion');
    const user = await askCode();
    const button = screen.getByRole('button', { name: 'Envoi en cours…' });
    expect(button).toBeDisabled();
    await user.click(button);
    await screen.findByLabelText('Code reçu par SMS');
    expect(calls).toBe(1);
  });
});

describe('Connexion par code SMS : étape code', () => {
  async function toCodeStep() {
    const view = renderApp('/connexion');
    const user = await askCode();
    const input = await screen.findByLabelText('Code reçu par SMS');
    return { ...view, user, input };
  }

  it('accepte uniquement 6 chiffres, sans appeler le serveur sinon', async () => {
    let calls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () => {
        calls++;
        return HttpResponse.json({}, { status: 500 });
      }),
    );
    const { user, input } = await toCodeStep();
    await user.type(input, '12ab');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Le code compte 6 chiffres.');
    expect(calls).toBe(0);
  });

  it('envoie numéro, code et un device_id UUID v4 conservé entre deux tentatives', async () => {
    const bodies: Record<string, string>[] = [];
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, async ({ request }) => {
        bodies.push((await request.json()) as Record<string, string>);
        return HttpResponse.json(apiError('invalid_otp', 'Code invalide ou expiré.'), {
          status: 401,
        });
      }),
    );
    const { user, input } = await toCodeStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    await screen.findByRole('alert');
    await user.clear(input);
    await user.type(input, '111111');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[0]).toMatchObject({ phone: '622 12 34 56', code: '048213' });
    expect(bodies[0]!.device_id).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
    expect(bodies[1]!.device_id).toBe(bodies[0]!.device_id);
  });

  it('affiche un message clair pour un code faux (401 invalid_otp)', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('invalid_otp', 'Code invalide ou expiré.'), { status: 401 }),
      ),
    );
    const { user, input } = await toCodeStep();
    await user.type(input, '000000');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Code refusé');
  });

  it('signale un compte désactivé (403)', async () => {
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('account_disabled', 'Ce compte est désactivé.'), {
          status: 403,
        }),
      ),
    );
    const { user, input } = await toCodeStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('compte est désactivé');
  });

  it('permet de changer de numéro et de demander un nouveau code', async () => {
    let otpCalls = 0;
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () => {
        otpCalls++;
        return HttpResponse.json(exampleOtp, { status: 202 });
      }),
    );
    const { user } = await toCodeStep();
    skipSeconds(46);
    await user.click(screen.getByRole('button', { name: 'Renvoyer le code' }));
    await waitFor(() => expect(otpCalls).toBe(2));
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    expect(await screen.findByLabelText('Numéro de téléphone')).toBeInTheDocument();
  });

  it("connecte l'utilisateur : jetons enregistrés, puis son profil s'affiche", async () => {
    const { user, input, services, storage } = await toCodeStep();
    await user.type(input, '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
    expect(screen.getByText('+224 ******56')).toBeInTheDocument();
    expect(services.tokens.getAccess()).toBe('access-1');
    expect(services.tokens.getRefresh()).toBe('refresh-1');
    // Aucune donnée personnelle dans le stockage : device_id, jeton, repère aléatoire de session et
    // « accueil déjà vu » (FE-044).
    const stored: string[] = [];
    for (let i = 0; i < storage.length; i++) stored.push(storage.key(i)!);
    expect(stored.sort()).toEqual([
      'boutik224.device_id',
      'boutik224.refresh',
      'boutik224.session',
      'boutik224.welcome',
    ]);
    expect(storage.getItem('boutik224.welcome')).toBe('1');
  });
});
