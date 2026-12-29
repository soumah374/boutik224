/** QA BE-012-b : un geste, un SMS. Une seule garde, quel que soit le chemin, et 45 s entre deux. */
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { skipSeconds } from '../../test/clocks';
import { API, apiError, server } from '../../test/server';
import { memoryStorage, renderApp } from '../../test/render';

const PHONE = '622 12 34 56';
const OTHER = '655 00 00 01';
const SEND = 'Recevoir le code';
const RESEND = 'Renvoyer le code';
const TEAM = 'J’ai un code de l’équipe';
const TEAM_SEND = 'Recevoir un code par SMS';
const CHANGE = 'Changer de numéro';
const WAIT = /Nouveau SMS possible dans \d+ secondes/;

const accepted = () =>
  HttpResponse.json({ expires_in: 300, challenge_id: 'demande' }, { status: 202 });

const limited = (retryAfter?: string) =>
  HttpResponse.json(apiError('rate_limited', 'x'), {
    status: 429,
    ...(retryAfter && { headers: { 'Retry-After': retryAfter } }),
  });

function otp(response: () => Response | Promise<Response> = accepted) {
  const calls = { otp: 0 };
  server.use(
    http.post(`${API}/api/v1/auth/otp/`, () => {
      calls.otp++;
      return response();
    }),
  );
  return calls;
}

function held() {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  const calls = otp(async () => {
    await gate;
    return accepted();
  });
  return { calls, release: () => release() };
}

type User = ReturnType<typeof userEvent.setup>;

async function open(options: Parameters<typeof renderApp>[1] = {}, phone = PHONE) {
  const view = renderApp('/connexion', options);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Numéro de téléphone'), phone);
  return { ...view, user };
}

async function smsStep(options: Parameters<typeof renderApp>[1] = {}) {
  const view = await open(options);
  await view.user.click(screen.getByRole('button', { name: SEND }));
  await screen.findByLabelText('Code reçu par SMS');
  return view;
}

const button = (name: string) => screen.getByRole('button', { name });

async function retype(user: User, phone: string) {
  const input = await screen.findByLabelText('Numéro de téléphone');
  await user.clear(input);
  await user.type(input, phone);
}

afterEach(() => vi.restoreAllMocks());

describe('Délai de 45 secondes avant un nouveau SMS', () => {
  it('ferme le renvoi dès l’arrivée, dit combien attendre, puis le rouvre', async () => {
    const calls = otp();
    const { user, container } = await smsStep();
    expect(button(RESEND)).toBeDisabled();
    expect(button(RESEND)).toHaveAccessibleDescription(WAIT);
    expect(await axe(container)).toHaveNoViolations();
    await user.click(button(RESEND));
    expect(calls.otp).toBe(1);

    skipSeconds(46);
    expect(button(RESEND)).toBeEnabled();
    expect(screen.queryByText(WAIT)).not.toBeInTheDocument();
    await user.click(button(RESEND));
    await waitFor(() => expect(calls.otp).toBe(2));
  });

  it('annonce le délai une fois, sans le relire à chaque seconde, puis la réouverture', async () => {
    otp();
    await smsStep();
    const visible = screen.getByTestId('sms-wait');
    expect(visible.closest('[aria-live], [role="status"], [role="alert"]')).toBeNull();
    const announce = screen.getByTestId('sms-announce');
    expect(announce).toHaveAttribute('aria-live', 'polite');
    const first = announce.textContent;
    expect(first).toMatch(WAIT);
    skipSeconds(20);
    expect(visible).toHaveTextContent(/dans 2\d secondes/);
    expect(announce.textContent).toBe(first);
    skipSeconds(30);
    expect(announce).toHaveTextContent('Vous pouvez demander un nouveau SMS.');
  });

  it('un double envoi du formulaire ne demande qu’un SMS', async () => {
    const calls = otp();
    await open();
    const send = button(SEND);
    act(() => {
      send.click();
      send.click();
    });
    await screen.findByLabelText('Code reçu par SMS');
    expect(calls.otp).toBe(1);
  });

  it('vaut après « Changer de numéro » pour le même numéro, pas pour un autre', async () => {
    const calls = otp();
    const { user } = await smsStep();
    await user.click(button(CHANGE));
    await retype(user, '+224 622 12 34 56');
    expect(button('Recevoir un nouveau code')).toBeDisabled();
    await retype(user, OTHER);
    expect(button(SEND)).toBeEnabled();
    expect(calls.otp).toBe(1);
  });

  it('vaut aussi depuis l’écran du code de l’équipe', async () => {
    const calls = otp();
    const { user } = await smsStep();
    await user.click(button(TEAM));
    expect(await screen.findByRole('button', { name: TEAM_SEND })).toBeDisabled();
    expect(button(TEAM_SEND)).toHaveAccessibleDescription(WAIT);
    expect(calls.otp).toBe(1);
  });

  it('survit au rechargement, sans garder le numéro', async () => {
    const calls = otp();
    const tabStorage = memoryStorage();
    const first = await smsStep({ tabStorage });
    first.unmount();
    const { user } = await open({ tabStorage });
    expect(button('Recevoir un nouveau code')).toBeDisabled();
    expect(screen.getByTestId('sms-wait')).toHaveTextContent(WAIT);
    const stored = Array.from({ length: tabStorage.length }, (_, i) =>
      tabStorage.getItem(tabStorage.key(i)!),
    ).join();
    expect(stored.replace(/\s/g, '')).not.toContain('12345');
    skipSeconds(46);
    await user.click(button('Recevoir un nouveau code'));
    await waitFor(() => expect(calls.otp).toBe(2));
  });

  it('survit au rechargement même si la réponse n’est jamais arrivée', async () => {
    held();
    const tabStorage = memoryStorage();
    const first = await open({ tabStorage });
    await first.user.click(button(SEND));
    first.unmount();
    await open({ tabStorage });
    expect(button(SEND)).toBeDisabled();
  });

  it.each(['abc', '-1', String(Date.now() + 3_600_000)])(
    'ignore une heure conservée illisible ou future (%s)',
    async (value) => {
      await open({ tabStorage: memoryStorage({ 'boutik224.sms_sent': value }) });
      expect(button(SEND)).toBeEnabled();
    },
  );

  it('n’enferme pas après un numéro refusé (400) : seul le double toucher reste couvert', async () => {
    const calls = otp(() =>
      HttpResponse.json(apiError('validation_error', 'x', { phone: ['x'] }), { status: 400 }),
    );
    const { user } = await open();
    await user.click(button(SEND));
    await screen.findByRole('alert');
    skipSeconds(3);
    expect(button(SEND)).toBeEnabled();
    await user.click(button(SEND));
    await waitFor(() => expect(calls.otp).toBe(2));
  });

  it('après un 429, reste fermé tout le délai imposé par le serveur, sans annonce contraire', async () => {
    const calls = otp(() => limited('900'));
    const { user } = await open();
    await user.click(button(SEND));
    expect(await screen.findByRole('alert')).toHaveTextContent('Réessayez dans 15 minutes');
    skipSeconds(60);
    expect(button(SEND)).toBeDisabled();
    expect(button(SEND)).toHaveAccessibleDescription(/Nouveau SMS possible dans 14 minutes/);
    expect(screen.getByTestId('sms-announce')).not.toHaveTextContent('Vous pouvez demander');
    skipSeconds(841);
    expect(button(SEND)).toBeEnabled();
    await user.click(button(SEND));
    await waitFor(() => expect(calls.otp).toBe(2));
  });

  it('un 429 ne ferme pas l’envoi pour un autre numéro', async () => {
    otp(() => limited('900'));
    const { user } = await open();
    await user.click(button(SEND));
    await screen.findByRole('alert');
    await retype(user, OTHER);
    expect(button(SEND)).toBeEnabled();
  });

  it('borne à une heure un délai démesuré', async () => {
    otp(() => limited('999999'));
    const { user } = await open();
    await user.click(button(SEND));
    await screen.findByRole('alert');
    skipSeconds(3590);
    expect(button(SEND)).toBeDisabled();
    skipSeconds(11);
    expect(button(SEND)).toBeEnabled();
  });

  // 503 : le serveur a pu décompter le quota du numéro avant de tomber en panne.
  it.each([
    ['503', () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 })],
    ['429 sans délai', () => limited()],
  ])('garde les 45 secondes après un %s', async (_label, response) => {
    otp(response);
    const { user } = await open();
    await user.click(button(SEND));
    await screen.findByRole('alert');
    skipSeconds(3);
    expect(button(SEND)).toBeDisabled();
    skipSeconds(43);
    expect(button(SEND)).toBeEnabled();
  });

  it('garde le délai quand le sort de la demande est inconnu (réseau coupé)', async () => {
    otp(() => HttpResponse.error());
    const { user } = await open();
    await user.click(button(SEND));
    await screen.findByRole('alert');
    skipSeconds(3);
    expect(button(SEND)).toBeDisabled();
  });
});

describe('Une seule demande à la fois pour un numéro', () => {
  async function resending() {
    otp();
    const view = await smsStep();
    skipSeconds(46);
    const { calls, release } = held();
    await view.user.click(button(RESEND));
    return { ...view, calls, release };
  }

  it('renvoi en route, puis écran du code de l’équipe : bouton fermé', async () => {
    const { user, calls, release } = await resending();
    skipSeconds(100);
    await user.click(button(TEAM));
    expect(await screen.findByRole('button', { name: TEAM_SEND })).toBeDisabled();
    expect(calls.otp).toBe(1);
    release();
  });

  it('renvoi en route, puis « Changer de numéro » : bouton fermé', async () => {
    const { user, calls, release } = await resending();
    skipSeconds(100);
    await user.click(button(CHANGE));
    await retype(user, PHONE);
    expect(screen.getByRole('button', { name: /^Recevoir (un nouveau|le) code$/ })).toBeDisabled();
    expect(calls.otp).toBe(1);
    release();
  });
});

const SUBMIT = 'Se connecter';
const refused = () => HttpResponse.json(apiError('invalid_otp', 'x'), { status: 401 });

async function submit(user: User) {
  await user.type(screen.getByLabelText(/^Code (reçu|donné)/), '048213');
  await user.click(button(SUBMIT));
}

describe('Après un renvoi (MAJEUR 2)', () => {
  it('dit d’attendre le nouveau SMS et donne l’heure de la demande à Conakry', async () => {
    otp();
    const { user } = await smsStep();
    skipSeconds(46);
    vi.spyOn(Date, 'now').mockReturnValue(Date.UTC(2026, 11, 28, 14, 32, 10));
    await user.click(button(RESEND));
    expect(
      await screen.findByText(
        'Nouveau SMS demandé à 14:32. Attendez-le, puis saisissez son code. L’ancien code ne marche plus ici.',
      ),
    ).toHaveAttribute('role', 'status');
  });

  it('place ce message avant le champ, pour qu’il soit lu avant la saisie', async () => {
    otp();
    const { user } = await smsStep();
    skipSeconds(46);
    await user.click(button(RESEND));
    const message = await screen.findByText(/Nouveau SMS demandé/);
    const field = screen.getByLabelText('Code reçu par SMS');
    expect(message.compareDocumentPosition(field) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('au refus, invite à essayer une fois l’autre SMS, sans essai automatique', async () => {
    otp();
    let verifies = 0;
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () => {
        verifies++;
        return refused();
      }),
    );
    const { user } = await smsStep();
    await submit(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Code refusé. Vérifiez les 6 chiffres. Vous avez un autre SMS ? Essayez une fois son code.',
    );
    expect(verifies).toBe(1);
  });
});

describe('Réponse à la demande perdue (MAJEUR 3)', () => {
  const LOST = 'Si un SMS arrive, son code ne marchera pas : demandez un nouveau code.';

  it.each([
    ['réseau coupé', () => HttpResponse.error()],
    ['503', () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 })],
    ['500', () => HttpResponse.json(apiError('server_error', 'x'), { status: 500 })],
  ])('premier envoi, %s : le dit', async (_label, response) => {
    otp(response);
    const { user } = await open();
    await user.click(button(SEND));
    expect(await screen.findByRole('alert')).toHaveTextContent(LOST);
  });

  it('ne l’ajoute pas à un refus net (429)', async () => {
    otp(() => HttpResponse.json(apiError('rate_limited', 'x'), { status: 429 }));
    const { user } = await open();
    await user.click(button(SEND));
    expect(await screen.findByRole('alert')).not.toHaveTextContent('Si un SMS arrive');
  });

  it('renvoi perdu : le SMS précédent reste le bon, avec le délai', async () => {
    otp();
    const { user } = await smsStep();
    skipSeconds(46);
    otp(() => HttpResponse.error());
    await user.click(button(RESEND));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Si un nouveau SMS arrive, son code ne marchera pas. Le code du SMS précédent marche encore.',
    );
    expect(button(RESEND)).toHaveAccessibleDescription(WAIT);
  });
});

describe('Points mineurs de la QA', () => {
  it('dit pourquoi le SMS est fermé, sur l’écran de l’équipe, après un blocage des SMS', async () => {
    otp();
    server.use(
      http.post(`${API}/api/v1/auth/verify/`, () =>
        HttpResponse.json(apiError('rate_limited', 'x'), {
          status: 429,
          headers: { 'Retry-After': '900' },
        }),
      ),
    );
    const { user } = await smsStep();
    await submit(user);
    await waitFor(() => expect(button(SUBMIT)).toBeDisabled());
    skipSeconds(46);
    await user.click(button(TEAM));
    expect(await screen.findByRole('button', { name: TEAM_SEND })).toHaveAccessibleDescription(
      /Trop d’essais avec les codes SMS\. Nouveau SMS possible dans 1\d minutes\./,
    );
  });

  it('n’affirme aucune demande pour le numéro ressaisi après un rechargement', async () => {
    otp();
    const tabStorage = memoryStorage();
    const first = await smsStep({ tabStorage });
    first.unmount();
    const { user } = await open({ tabStorage }, OTHER);
    await user.click(button('Saisir le code du SMS'));
    expect(await screen.findByLabelText('Code reçu par SMS')).toHaveAccessibleDescription(
      'Si vous avez demandé un SMS pour le +224 655 00 00 01, saisissez son code.',
    );
  });

  it('rend le focus au champ du code après un renvoi au clavier', async () => {
    otp();
    const { user } = await smsStep();
    skipSeconds(46);
    button(RESEND).focus();
    await user.keyboard('{Enter}');
    await screen.findByText(/Nouveau SMS demandé/);
    expect(screen.getByLabelText('Code reçu par SMS')).toHaveFocus();
  });

  it('quota de SMS atteint : rappelle que le dernier code reste utilisable', async () => {
    otp();
    const { user } = await smsStep();
    skipSeconds(46);
    otp(() =>
      HttpResponse.json(apiError('rate_limited', 'x'), {
        status: 429,
        headers: { 'Retry-After': '900' },
      }),
    );
    await user.click(button(RESEND));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Trop de tentatives. Réessayez dans 15 minutes. Le code du dernier SMS reste utilisable.',
    );
  });

  it('dit que le code a expiré plutôt que « refusé »', async () => {
    otp();
    server.use(http.post(`${API}/api/v1/auth/verify/`, refused));
    const { user } = await smsStep();
    skipSeconds(301);
    await submit(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Ce code a expiré. Touchez « Renvoyer le code ».',
    );
  });

  it('retire l’invitation à saisir un SMS quand son code a expiré', async () => {
    const { release } = held();
    const { user } = await open();
    await user.click(button(SEND));
    await user.click(button(TEAM));
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent('Quand il arrive');
    skipSeconds(301);
    await user.click(button(CHANGE));
    expect(screen.queryByText(/Quand il arrive/)).not.toBeInTheDocument();
  });

  it('oublie l’identifiant et le délai quand une session s’ouvre ailleurs', async () => {
    otp();
    const { services, tabStorage } = await smsStep();
    expect(tabStorage.length).toBe(2);
    act(() => services.tokens.set({ access: 'a', refresh: 'r' }));
    expect(tabStorage.length).toBe(0);
  });
});
