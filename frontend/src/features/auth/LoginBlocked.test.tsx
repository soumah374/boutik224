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
afterEach(() => vi.useRealTimers());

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
