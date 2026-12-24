import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, exampleTokens, server } from '../../test/server';
import { renderApp } from '../../test/render';

const PHONE = '622 12 34 56';
const OTHER = '655 00 00 01';
const HAVE_CODE = 'J’ai déjà un code';
const TEAM_CODE = 'L’équipe m’a donné un nouveau code';
const SUBMIT = 'Se connecter';
const RESEND = /Renvoyer le code|Recevoir un nouveau code par SMS/;

const tooMany = (headers: Record<string, string> = { 'Retry-After': '900' }) =>
  HttpResponse.json(apiError('rate_limited', 'Trop de demandes.'), { status: 429, headers });

const connected = () => HttpResponse.json(exampleTokens);

/** Réponses successives de /auth/verify/ ; la dernière se répète. */
function verifyReplies(...replies: (() => Response)[]) {
  const calls = { verify: 0, otp: 0 };
  server.use(
    http.post(`${API}/api/v1/auth/verify/`, () =>
      replies[Math.min(calls.verify++, replies.length - 1)]!(),
    ),
    http.post(`${API}/api/v1/auth/otp/`, () => {
      calls.otp++;
      return HttpResponse.json({ expires_in: 300 }, { status: 202 });
    }),
  );
  return calls;
}

type User = ReturnType<typeof userEvent.setup>;

async function toCodeStep(user: User, path: 'sms' | 'direct' = 'direct', phone = PHONE) {
  await user.type(await screen.findByLabelText('Numéro de téléphone'), phone);
  await user.click(
    screen.getByRole('button', { name: path === 'sms' ? 'Recevoir le code' : HAVE_CODE }),
  );
  return screen.findByLabelText(path === 'sms' ? 'Code reçu par SMS' : 'Code à 6 chiffres');
}

async function submitCode(user: User, input: HTMLElement) {
  await user.clear(input);
  await user.type(input, '048213');
  await user.click(screen.getByRole('button', { name: SUBMIT }));
}

async function blocked(path: 'sms' | 'direct' = 'direct') {
  const view = renderApp('/connexion');
  const user = userEvent.setup();
  const input = await toCodeStep(user, path);
  await submitCode(user, input);
  await screen.findByRole('alert');
  return { ...view, user, input };
}

const verifyButton = () => screen.getByRole('button', { name: SUBMIT });
const resendButton = () => screen.getByRole('button', { name: RESEND });
const visibleWait = () => screen.getByTestId('verify-wait');

/** Avance l'horloge puis simule le retour sur l'onglet (les minuteurs y sont ralentis). */
function comeBackAfter(seconds: number) {
  act(() => {
    vi.setSystemTime(Date.now() + seconds * 1000);
    document.dispatchEvent(new Event('visibilitychange'));
  });
}

beforeEach(() => vi.useFakeTimers({ toFake: ['Date'] }));
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

/**
 * Deux horloges indépendantes : `wall` (celle de l'appareil, que l'on peut régler) et `elapsed`
 * (temps réel écoulé appareil éveillé, `performance.now()`). En veille, seule la première avance.
 */
function clocks() {
  const real = performance.now.bind(performance);
  let offset = 0;
  vi.spyOn(performance, 'now').mockImplementation(() => real() + offset);
  return ({ wall = 0, elapsed = 0 }) => {
    act(() => {
      offset += elapsed * 1000;
      vi.setSystemTime(Date.now() + wall * 1000);
      document.dispatchEvent(new Event('visibilitychange'));
    });
  };
}

describe.each(['sms', 'direct'] as const)('429 à la vérification (parcours %s)', (path) => {
  it('affiche le délai, désactive vérification et renvoi, sans inviter à redemander', async () => {
    const calls = verifyReplies(() => tooMany());
    const { user, input, container } = await blocked(path);

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Trop d’essais. Réessayez dans 15 minutes. Un nouveau code par SMS ne lève pas ce blocage.',
    );
    expect(visibleWait()).toHaveTextContent('Réessayez dans 15 minutes.');
    expect(verifyButton()).toBeDisabled();
    expect(resendButton()).toBeDisabled();
    expect(verifyButton()).toHaveAccessibleDescription(/Réessayez dans 15 minutes/);
    expect(await axe(container)).toHaveNoViolations();

    const sent = calls.otp;
    await user.click(resendButton());
    await user.type(input, '{Enter}');
    expect(calls.otp).toBe(sent);
    expect(calls.verify).toBe(1);
    expect(screen.queryByText('Un nouveau code a été envoyé.')).not.toBeInTheDocument();
  });
});

describe('Délai de blocage', () => {
  it('reste juste au retour d’un onglet en arrière-plan, puis tout est réactivé', async () => {
    verifyReplies(() => tooMany());
    await blocked('sms');

    comeBackAfter(600);
    expect(visibleWait()).toHaveTextContent('Réessayez dans 5 minutes.');
    expect(verifyButton()).toBeDisabled();

    comeBackAfter(301);
    expect(verifyButton()).toBeEnabled();
    expect(resendButton()).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByText('Vous pouvez réessayer.')).toHaveAttribute('role', 'status');
  });

  it('se débloque aussi sans changement d’onglet', async () => {
    verifyReplies(() => tooMany({ 'Retry-After': '30' }));
    await blocked();
    act(() => void vi.setSystemTime(Date.now() + 31_000));
    await waitFor(() => expect(verifyButton()).toBeEnabled(), { timeout: 2500 });
  });

  it('n’est annoncé qu’une fois : le temps qui passe ne change pas l’annonce', async () => {
    verifyReplies(() => tooMany());
    await blocked();
    const alert = screen.getByRole('alert');
    const announced = alert.textContent;

    comeBackAfter(600);

    expect(screen.getByRole('alert')).toBe(alert);
    expect(alert.textContent).toBe(announced);
    expect(visibleWait().closest('[role="alert"], [role="status"], [aria-live]')).toBeNull();
  });

  it.each([
    ['absent', {}],
    ['illisible', { 'Retry-After': 'Wed, 21 Oct 2026 07:28:00 GMT' }],
    ['nul', { 'Retry-After': '0' }],
  ] as [string, Record<string, string>][])(
    'Retry-After %s : message générique, attente d’une minute',
    async (_label, headers) => {
      verifyReplies(() => tooMany(headers));
      await blocked();
      const generic = 'Trop d’essais. Patientez quelques minutes, puis réessayez.';
      expect(screen.getByRole('alert')).toHaveTextContent(generic);
      expect(visibleWait()).toHaveTextContent(generic);
      expect(verifyButton()).toBeDisabled();
      expect(resendButton()).toBeDisabled();
      comeBackAfter(61);
      expect(verifyButton()).toBeEnabled();
    },
  );
});

describe('Blocage et numéro', () => {
  it('laisse changer de numéro : un autre numéro n’est pas bloqué', async () => {
    verifyReplies(() => tooMany(), connected);
    const { user } = await blocked();
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    await user.type(await screen.findByLabelText('Numéro de téléphone'), OTHER);
    expect(screen.getByRole('button', { name: 'Recevoir le code' })).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: HAVE_CODE }));
    const input = await screen.findByLabelText('Code à 6 chiffres');
    expect(verifyButton()).toBeEnabled();
    await submitCode(user, input);
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
  });

  it.each([PHONE, '+224 622 12 34 56', '00224622123456'])(
    'revenir au numéro bloqué (« %s ») ne débloque rien',
    async (same) => {
      const calls = verifyReplies(() => tooMany());
      const { user } = await blocked();
      await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
      await user.type(await screen.findByLabelText('Numéro de téléphone'), same);

      const send = screen.getByRole('button', { name: 'Recevoir le code' });
      expect(send).toBeDisabled();
      expect(visibleWait()).toHaveTextContent('Réessayez dans 15 minutes.');
      expect(send).toHaveAccessibleDescription(/Réessayez dans 15 minutes/);
      await user.type(screen.getByLabelText('Numéro de téléphone'), '{Enter}');
      expect(calls.otp).toBe(0);

      await user.click(screen.getByRole('button', { name: HAVE_CODE }));
      await screen.findByLabelText('Code à 6 chiffres');
      expect(verifyButton()).toBeDisabled();
      expect(resendButton()).toBeDisabled();
    },
  );

  it('garde le blocage après avoir quitté l’écran de connexion', async () => {
    verifyReplies(() => tooMany());
    const { user } = await blocked();
    const nav = () => within(screen.getByRole('navigation', { name: 'Navigation principale' }));
    await user.click(nav().getByRole('link', { name: 'Accueil' }));
    // Non connecté, « Profil » (en-tête) ramène à la connexion.
    await user.click(screen.getByRole('link', { name: 'Profil' }));
    await toCodeStep(user);
    expect(verifyButton()).toBeDisabled();
  });
});

describe('Code donné par l’équipe pendant le blocage', () => {
  it('permet de le saisir sans attendre, sans rouvrir le renvoi par SMS', async () => {
    const calls = verifyReplies(() => tooMany(), connected);
    const { user, input } = await blocked();

    await user.click(screen.getByRole('button', { name: TEAM_CODE }));

    expect(input).toHaveValue('');
    expect(input).toHaveFocus();
    expect(verifyButton()).toBeEnabled();
    expect(resendButton()).toBeDisabled();
    await submitCode(user, input);
    expect(await screen.findByRole('heading', { name: 'Mariama Diallo' })).toBeInTheDocument();
    expect(calls.verify).toBe(2);
    expect(calls.otp).toBe(0);
  });

  it('un nouveau 429 rétablit le blocage', async () => {
    const calls = verifyReplies(() => tooMany());
    const { user, input } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await submitCode(user, input);
    await waitFor(() => expect(calls.verify).toBe(2));
    await waitFor(() => expect(verifyButton()).toBeDisabled());
    expect(screen.getByRole('button', { name: TEAM_CODE })).toBeInTheDocument();
  });

  it('un 401 prouve que le blocage est levé', async () => {
    verifyReplies(
      () => tooMany(),
      () => HttpResponse.json(apiError('invalid_otp', 'x'), { status: 401 }),
    );
    const { user, input } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await submitCode(user, input);
    expect(await screen.findByText(/Code incorrect ou expiré/)).toBeInTheDocument();
    expect(verifyButton()).toBeEnabled();
    expect(resendButton()).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
  });

  it('une panne (503) laisse réessayer le code de l’équipe', async () => {
    verifyReplies(
      () => tooMany(),
      () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 }),
    );
    const { user, input } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await submitCode(user, input);
    expect(await screen.findByText(/momentanément impossible/)).toBeInTheDocument();
    expect(verifyButton()).toBeEnabled();
    expect(resendButton()).toBeDisabled();
  });
});

describe('Les autres réponses ne bloquent rien', () => {
  it('429 à la demande de code : la saisie du code reste ouverte', async () => {
    server.use(http.post(`${API}/api/v1/auth/otp/`, () => tooMany()));
    renderApp('/connexion');
    const user = userEvent.setup();
    await toCodeStep(user);
    await user.click(resendButton());
    await user.click(screen.getByRole('checkbox', { name: /annuler mon code/ }));
    await user.click(screen.getByRole('button', { name: 'Envoyer le nouveau code' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Trop de tentatives.');
    expect(verifyButton()).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
  });

  it.each([
    ['401', () => HttpResponse.json(apiError('invalid_otp', 'x'), { status: 401 }), /incorrect/],
    ['503', () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 }), /Gardez/],
    ['hors ligne', () => HttpResponse.error(), /Pas de connexion/],
  ])('%s : vérification et renvoi restent actifs', async (_label, reply, message) => {
    verifyReplies(reply);
    await blocked();
    expect(screen.getByRole('alert')).toHaveTextContent(message);
    expect(verifyButton()).toBeEnabled();
    expect(resendButton()).toBeEnabled();
    expect(screen.queryByRole('button', { name: TEAM_CODE })).not.toBeInTheDocument();
  });
});

describe('Corrections QA : saisie après le code de l’équipe', () => {
  it.each(['sms', 'direct'] as const)(
    'Entrée sur le champ vide reste en français (%s)',
    async (path) => {
      verifyReplies(() => tooMany());
      const { user, input } = await blocked(path);
      await user.click(screen.getByRole('button', { name: TEAM_CODE }));
      await user.type(input, '{Enter}');
      expect(await screen.findByText('Le code compte 6 chiffres.')).toBeInTheDocument();
      expect(screen.queryByText(/Invalid input/)).not.toBeInTheDocument();
    },
  );

  it('un second 429 dit que le code de l’équipe n’a pas été lu', async () => {
    const calls = verifyReplies(() => tooMany());
    const { user, input } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await submitCode(user, input);
    await waitFor(() => expect(calls.verify).toBe(2));
    const refused =
      'Trop d’essais. Votre code n’a pas été lu. Réessayez dans 15 minutes. S’il ne marche plus, rappelez l’équipe.';
    await waitFor(() => expect(visibleWait()).toHaveTextContent(refused));
    expect(screen.getByRole('alert')).toHaveTextContent(refused);
  });
});

describe('Corrections QA : horloge de l’appareil', () => {
  it('reculée d’une heure : jamais plus que le délai du serveur, qui finit à temps', async () => {
    const pass = clocks();
    verifyReplies(() => tooMany());
    await blocked();

    pass({ wall: -3600 });
    expect(visibleWait()).toHaveTextContent('Réessayez dans 15 minutes.');
    pass({ wall: 600, elapsed: 600 });
    expect(visibleWait()).toHaveTextContent('Réessayez dans 5 minutes.');
    pass({ wall: 301, elapsed: 301 });
    expect(verifyButton()).toBeEnabled();
  });

  it('reculée, puis appareil en veille : la veille compte', async () => {
    const pass = clocks();
    verifyReplies(() => tooMany());
    await blocked();
    pass({ wall: -3600 });
    pass({ wall: 901 });
    expect(verifyButton()).toBeEnabled();
  });

  it('avancée : le blocage finit plus tôt, et un nouveau 429 le rétablit', async () => {
    const pass = clocks();
    verifyReplies(() => tooMany());
    const { user, input } = await blocked();
    pass({ wall: 3600 });
    expect(verifyButton()).toBeEnabled();
    await submitCode(user, input);
    await waitFor(() => expect(verifyButton()).toBeDisabled());
  });

  it('figée ou corrigée en continu : le temps réel écoulé suffit', async () => {
    const pass = clocks();
    verifyReplies(() => tooMany());
    await blocked();
    pass({ elapsed: 901 });
    expect(verifyButton()).toBeEnabled();
  });

  it.each(['86400', '999999999999999999999', '9'.repeat(400)])(
    'Retry-After démesuré (%#) : borné à une heure',
    async (value) => {
      verifyReplies(() => tooMany({ 'Retry-After': value }));
      await blocked();
      expect(visibleWait()).toHaveTextContent('Réessayez dans 60 minutes.');
      comeBackAfter(3601);
      expect(verifyButton()).toBeEnabled();
    },
  );
});

describe('Corrections QA : focus et lecture d’écran', () => {
  it.each(['sms', 'direct'] as const)('au 429, le focus revient au champ (%s)', async (path) => {
    verifyReplies(() => tooMany());
    const { input } = await blocked(path);
    await waitFor(() => expect(input).toHaveFocus());
  });

  it('« Garder mon code » pendant un blocage rend le focus au champ', async () => {
    let release = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, async () => {
        await gate;
        return tooMany();
      }),
    );
    renderApp('/connexion');
    const user = userEvent.setup();
    const input = await toCodeStep(user);
    await user.click(resendButton());
    await submitCode(user, input);
    release();
    await screen.findByRole('alert');
    await user.click(screen.getByRole('button', { name: 'Garder mon code' }));
    expect(input).toHaveFocus();
  });

  it('l’annonce se vide ensuite : le message n’est pas lu deux fois', async () => {
    verifyReplies(() => tooMany());
    await blocked();
    await waitFor(() => expect(screen.getByRole('alert')).toBeEmptyDOMElement(), {
      timeout: 4500,
    });
    expect(visibleWait()).toHaveTextContent('Réessayez dans 15 minutes.');
  }, 8000);

  it('à l’étape du numéro, ne demande pas de saisir un code et annonce quoi toucher', async () => {
    verifyReplies(() => tooMany());
    const { user } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
    expect(visibleWait()).not.toHaveTextContent('Saisissez le code');
    expect(visibleWait()).toHaveTextContent('Réessayez dans 15 minutes.');
    expect(screen.getByRole('alert')).toHaveTextContent('touchez « J’ai déjà un code »');
  });
});

describe('Levée du blocage', () => {
  it('403 (compte désactivé) après le code de l’équipe', async () => {
    verifyReplies(
      () => tooMany(),
      () => HttpResponse.json(apiError('account_disabled', 'x'), { status: 403 }),
    );
    const { user, input } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await submitCode(user, input);
    expect(await screen.findByText(/Ce compte est désactivé/)).toBeInTheDocument();
    expect(resendButton()).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
  });

  it('connexion réussie : le numéro n’est plus bloqué après la déconnexion', async () => {
    verifyReplies(() => tooMany(), connected);
    const { user, input } = await blocked();
    await user.click(screen.getByRole('button', { name: TEAM_CODE }));
    await submitCode(user, input);
    await user.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/));
    await user.click(screen.getByRole('link', { name: 'Profil' }));
    await toCodeStep(user);
    expect(verifyButton()).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
  });

  it('un nouvel essai après l’échéance efface « Vous pouvez réessayer. »', async () => {
    verifyReplies(
      () => tooMany(),
      () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 }),
    );
    const { user, input } = await blocked();
    comeBackAfter(901);
    expect(screen.getByText('Vous pouvez réessayer.')).toBeInTheDocument();
    await submitCode(user, input);
    expect(await screen.findByText(/momentanément impossible/)).toBeInTheDocument();
    expect(screen.queryByText('Vous pouvez réessayer.')).not.toBeInTheDocument();
  });

  it('sans Retry-After, attend bien 60 secondes', async () => {
    verifyReplies(() => tooMany({}));
    await blocked();
    comeBackAfter(58);
    expect(verifyButton()).toBeDisabled();
    comeBackAfter(3);
    expect(verifyButton()).toBeEnabled();
  });
});
