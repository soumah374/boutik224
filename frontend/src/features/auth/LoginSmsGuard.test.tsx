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

  it.each([
    ['503', () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 })],
    ['429', () => HttpResponse.json(apiError('rate_limited', 'x'), { status: 429 })],
  ])('n’enferme pas après un échec net (%s)', async (_label, response) => {
    const calls = otp(response);
    const { user } = await open();
    await user.click(button(SEND));
    await screen.findByRole('alert');
    // Seul le double toucher reste couvert.
    skipSeconds(3);
    expect(button(SEND)).toBeEnabled();
    await user.click(button(SEND));
    await waitFor(() => expect(calls.otp).toBe(2));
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
