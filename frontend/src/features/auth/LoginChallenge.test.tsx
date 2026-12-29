/** BE-012-b : le code reçu par SMS est lié à la demande, le code de l'équipe est à part. */
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { skipSeconds } from '../../test/clocks';
import { API, apiError, exampleTokens, server } from '../../test/server';
import { memoryStorage, renderApp } from '../../test/render';

const PHONE = '622 12 34 56';
const OTHER = '655 00 00 01';
const ENTRY = 'boutik224.sms_challenge';
const SEND = 'Recevoir le code';
const SEND_NEW = 'Recevoir un nouveau code';
const TEAM = 'J’ai un code de l’équipe';
const SMS = 'Saisir le code du SMS';
const SMS_LABEL = 'Code reçu par SMS';
const TEAM_LABEL = 'Code donné par l’équipe';
const SUBMIT = 'Se connecter';

const refused = () => HttpResponse.json(apiError('invalid_otp', 'x'), { status: 401 });
const unavailable = () => HttpResponse.json(apiError('otp_unavailable', 'x'), { status: 503 });
const tooMany = () =>
  HttpResponse.json(apiError('rate_limited', 'x'), {
    status: 429,
    headers: { 'Retry-After': '900' },
  });

/** `/otp/` numérote les identifiants ; `/verify/` garde les corps reçus. */
function api(verify: () => Response = () => HttpResponse.json(exampleTokens)) {
  const calls = { otp: 0, bodies: [] as Record<string, string>[] };
  server.use(
    http.post(`${API}/api/v1/auth/otp/`, () =>
      HttpResponse.json(
        { expires_in: 300, challenge_id: `demande-${++calls.otp}` },
        { status: 202 },
      ),
    ),
    http.post(`${API}/api/v1/auth/verify/`, async ({ request }) => {
      calls.bodies.push((await request.json()) as Record<string, string>);
      return verify();
    }),
  );
  return calls;
}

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

const accepted = (id = 'tardive') =>
  HttpResponse.json({ expires_in: 300, challenge_id: id }, { status: 202 });

type User = ReturnType<typeof userEvent.setup>;

async function open(options: Parameters<typeof renderApp>[1] = {}) {
  const view = renderApp('/connexion', options);
  await screen.findByLabelText('Numéro de téléphone');
  return { ...view, user: userEvent.setup() };
}

async function typePhone(user: User, phone = PHONE) {
  const input = screen.getByLabelText('Numéro de téléphone');
  await user.clear(input);
  await user.type(input, phone);
}

async function smsStep(options: Parameters<typeof renderApp>[1] = {}) {
  const view = await open(options);
  await typePhone(view.user);
  await view.user.click(screen.getByRole('button', { name: SEND }));
  const input = await screen.findByLabelText(SMS_LABEL);
  return { ...view, input };
}

async function submit(user: User, code = '048213') {
  const input = screen.getByLabelText(/^Code (reçu par SMS|donné par l’équipe)$/);
  await user.clear(input);
  await user.type(input, code);
  await user.click(screen.getByRole('button', { name: SUBMIT }));
}

const connected = () => screen.findByRole('heading', { name: 'Mariama Diallo' });

const dump = (storage: Storage) =>
  Array.from({ length: storage.length }, (_, i) => {
    const key = storage.key(i)!;
    return `${key}=${storage.getItem(key)}`;
  }).join('\n');

afterEach(() => vi.useRealTimers());

afterEach(() => vi.restoreAllMocks());

describe('Identifiant de la demande', () => {
  it('est envoyé avec le code reçu par SMS', async () => {
    const calls = api();
    const { user } = await smsStep();
    await submit(user);
    await connected();
    expect(calls.bodies[0]).toMatchObject({ phone: PHONE, challenge_id: 'demande-1' });
  });

  it('est celui du dernier renvoi', async () => {
    const calls = api();
    const { user } = await smsStep();
    skipSeconds(46);
    await user.click(screen.getByRole('button', { name: 'Renvoyer le code' }));
    await screen.findByText(/Attendez-le, puis saisissez son code/);
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('demande-2');
  });

  it('reste celui d’avant quand le renvoi échoue', async () => {
    const calls = api();
    const { user } = await smsStep();
    server.use(http.post(`${API}/api/v1/auth/otp/`, unavailable));
    skipSeconds(46);
    await user.click(screen.getByRole('button', { name: 'Renvoyer le code' }));
    await screen.findByRole('alert');
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('demande-1');
  });

  it('n’est jamais envoyé avec le code de l’équipe, même après un SMS', async () => {
    const calls = api();
    const { user, container } = await smsStep();
    await user.click(screen.getByRole('button', { name: TEAM }));
    const input = await screen.findByLabelText(TEAM_LABEL);
    expect(input).toHaveFocus();
    expect(input).toHaveAccessibleDescription(/l’équipe Boutik224 vous a donné/);
    expect(await axe(container)).toHaveNoViolations();
    await submit(user);
    await connected();
    expect(calls.bodies[0]).not.toHaveProperty('challenge_id');
  });

  it('permet de revenir au SMS après un toucher sur le code de l’équipe', async () => {
    const calls = api();
    const { user } = await smsStep();
    await user.click(screen.getByRole('button', { name: TEAM }));
    await user.click(await screen.findByRole('button', { name: SMS }));
    expect(await screen.findByLabelText(SMS_LABEL)).toHaveFocus();
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('demande-1');
    expect(calls.otp).toBe(1);
  });

  it('après un SMS demandé depuis le code de l’équipe, passe à sa saisie', async () => {
    const calls = api();
    const { user } = await open();
    await typePhone(user);
    await user.click(screen.getByRole('button', { name: TEAM }));
    await user.click(await screen.findByRole('button', { name: 'Recevoir un code par SMS' }));
    await screen.findByLabelText(SMS_LABEL);
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('demande-1');
  });

  it('ne change pas d’écran sous les doigts si un code de l’équipe est en cours de saisie', async () => {
    const release = slowOtp(accepted);
    const { user } = await open();
    await typePhone(user);
    await user.click(screen.getByRole('button', { name: TEAM }));
    await user.click(await screen.findByRole('button', { name: 'Recevoir un code par SMS' }));
    await user.type(screen.getByLabelText(TEAM_LABEL), '12');
    release();
    expect(await screen.findByRole('button', { name: SMS })).toBeInTheDocument();
    expect(screen.getByLabelText(TEAM_LABEL)).toHaveValue('12');
  });
});

describe('Réponse tardive de la demande de SMS', () => {
  async function leftPending() {
    const release = slowOtp(accepted);
    const view = await open();
    await typePhone(view.user);
    await view.user.click(screen.getByRole('button', { name: SEND }));
    await view.user.click(screen.getByRole('button', { name: TEAM }));
    await screen.findByLabelText(TEAM_LABEL);
    return { ...view, release };
  }

  it('garde l’identifiant : le SMS reçu reste utilisable', async () => {
    const calls = api();
    const { user, release } = await leftPending();
    expect(screen.queryByRole('button', { name: SMS })).not.toBeInTheDocument();
    release();
    expect(await screen.findByRole('alert')).toHaveTextContent(
      `Le SMS pour le +224 ${PHONE} a été demandé. Quand il arrive, touchez « ${SMS} ».`,
    );
    await user.click(screen.getByRole('button', { name: SMS }));
    await screen.findByLabelText(SMS_LABEL);
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('tardive');
  });

  it('ne propose pas le SMS d’un autre numéro', async () => {
    const { user, release } = await leftPending();
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    await typePhone(user, OTHER);
    await user.click(screen.getByRole('button', { name: TEAM }));
    release();
    await screen.findByRole('alert');
    expect(screen.queryByRole('button', { name: SMS })).not.toBeInTheDocument();
  });

  it('ne propose pas un second SMS tant que la demande est en cours', async () => {
    const { release } = await leftPending();
    const send = screen.getByRole('button', { name: 'Recevoir un code par SMS' });
    expect(send).toBeDisabled();
    release();
    await screen.findByRole('alert');
    // Le délai court ensuite depuis le départ de cette demande.
    expect(send).toBeDisabled();
    skipSeconds(46);
    expect(send).toBeEnabled();
  });

  it('ne remplace pas l’identifiant d’une demande plus récente', async () => {
    const release = slowOtp(() => accepted('ancienne'));
    const calls = { bodies: [] as Record<string, string>[] };
    const { user } = await open();
    await typePhone(user);
    await user.click(screen.getByRole('button', { name: SEND }));
    await user.click(screen.getByRole('button', { name: TEAM }));
    await user.click(await screen.findByRole('button', { name: 'Changer de numéro' }));
    await typePhone(user, OTHER);
    const arrived = new Promise<void>((resolve) => {
      server.events.on('response:mocked', ({ response }) => {
        void response
          .clone()
          .text()
          .then((body) => body.includes('ancienne') && resolve());
      });
    });
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () => accepted('recente')),
      http.post(`${API}/api/v1/auth/verify/`, async ({ request }) => {
        calls.bodies.push((await request.json()) as Record<string, string>);
        return HttpResponse.json(exampleTokens);
      }),
    );
    await user.click(screen.getByRole('button', { name: SEND }));
    await screen.findByLabelText(SMS_LABEL);
    release();
    await act(() => arrived);
    server.events.removeAllListeners();
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('recente');
  });
});

describe('Rechargement de la page', () => {
  async function reloaded() {
    const calls = api();
    const tabStorage = memoryStorage();
    const first = await smsStep({ tabStorage });
    first.unmount();
    const view = await open({ tabStorage });
    return { ...view, calls, tabStorage };
  }

  it('ne garde que l’identifiant et son échéance : ni numéro ni code', async () => {
    const calls = api(refused);
    const tabStorage = memoryStorage();
    const { user, storage } = await smsStep({ tabStorage });
    await submit(user);
    await screen.findByRole('alert');
    const stored = `${dump(tabStorage)}\n${dump(storage)}`;
    expect(stored).toContain('demande-1');
    expect(stored.replace(/\s/g, '')).not.toContain('12345');
    expect(stored).not.toContain('048213');
    expect(Object.keys(JSON.parse(tabStorage.getItem(ENTRY)!))).toEqual(['id', 'until']);
    expect(tabStorage.getItem('boutik224.sms_sent')).toMatch(/^\d+$/);
    expect(calls.otp).toBe(1);
  });

  it('fait ressaisir le numéro puis le code, sans nouveau SMS', async () => {
    const { user, calls, container, tabStorage } = await reloaded();
    expect(screen.getByText(/Un SMS a déjà été demandé/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: SEND_NEW })).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
    await typePhone(user);
    await user.keyboard('{Enter}');
    expect(await screen.findByLabelText(SMS_LABEL)).toHaveAccessibleDescription(
      /Si vous avez demandé un SMS pour le \+224/,
    );
    await submit(user);
    await connected();
    expect(calls.otp).toBe(1);
    expect(calls.bodies[0]!.challenge_id).toBe('demande-1');
    expect(tabStorage.getItem(ENTRY)).toBeNull();
  });

  it('n’affirme pas l’envoi à ce numéro, même en revenant du code de l’équipe', async () => {
    const { user } = await reloaded();
    await typePhone(user, OTHER);
    await user.click(screen.getByRole('button', { name: TEAM }));
    await user.click(await screen.findByRole('button', { name: SMS }));
    expect(await screen.findByLabelText(SMS_LABEL)).not.toHaveAccessibleDescription(/a été envoyé/);
  });

  it('exige le numéro avant de saisir le code', async () => {
    const { user } = await reloaded();
    await user.click(screen.getByRole('button', { name: SMS }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Saisissez votre numéro');
  });

  it('une faute de numéro, corrigée, ne fait pas perdre l’identifiant', async () => {
    const { user, tabStorage } = await reloaded();
    await typePhone(user, OTHER);
    await user.click(screen.getByRole('button', { name: SMS }));
    await user.click(await screen.findByRole('button', { name: 'Changer de numéro' }));
    expect(await screen.findByRole('button', { name: SMS })).toBeInTheDocument();
    expect(tabStorage.getItem(ENTRY)).not.toBeNull();
  });

  it('efface l’identifiant quand la personne passe à un autre numéro', async () => {
    api();
    const tabStorage = memoryStorage();
    const { user } = await smsStep({ tabStorage });
    await user.click(screen.getByRole('button', { name: 'Changer de numéro' }));
    // Le même numéro : rien à repayer.
    await typePhone(user);
    expect(screen.getByRole('button', { name: SMS })).toBeInTheDocument();
    await typePhone(user, OTHER);
    await user.click(screen.getByRole('button', { name: TEAM }));
    await screen.findByLabelText(TEAM_LABEL);
    expect(tabStorage.getItem(ENTRY)).toBeNull();
  });

  it.each([
    ['300 s données par l’API', 300, 300],
    ['moins si l’API le dit', 120, 120],
    ['5 minutes au plus', 3600, 300],
  ])('expire : %s', async (_label, expiresIn, seconds) => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'], shouldAdvanceTime: true });
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, () =>
        HttpResponse.json({ expires_in: expiresIn, challenge_id: 'x' }, { status: 202 }),
      ),
    );
    const tabStorage = memoryStorage();
    const view = renderApp('/connexion', { tabStorage });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.type(await screen.findByLabelText('Numéro de téléphone'), PHONE);
    await user.click(screen.getByRole('button', { name: SEND }));
    await screen.findByLabelText(SMS_LABEL);
    act(() => void vi.advanceTimersByTime((seconds - 10) * 1000));
    expect(tabStorage.getItem(ENTRY)).not.toBeNull();
    act(() => void vi.advanceTimersByTime(11_000));
    expect(tabStorage.getItem(ENTRY)).toBeNull();
    view.unmount();
  });

  it.each([
    ['périmé', { id: 'x', until: Date.now() - 1 }],
    ['à échéance trop lointaine (horloge reculée)', { id: 'x', until: Date.now() + 3_600_000 }],
    ['mal formé', { id: 4 }],
  ])('n’offre pas un identifiant %s, et l’efface', async (_label, entry) => {
    const tabStorage = memoryStorage({ [ENTRY]: JSON.stringify(entry) });
    await open({ tabStorage });
    expect(screen.queryByRole('button', { name: SMS })).not.toBeInTheDocument();
    expect(tabStorage.getItem(ENTRY)).toBeNull();
  });

  it('fonctionne sans stockage (refusé par le navigateur)', async () => {
    const calls = api();
    const broken = () => {
      throw new DOMException('refusé', 'SecurityError');
    };
    const { user } = await smsStep({
      tabStorage: { ...memoryStorage(), getItem: broken, setItem: broken, removeItem: broken },
    });
    await submit(user);
    await connected();
    expect(calls.bodies[0]!.challenge_id).toBe('demande-1');
  });
});

describe('Code refusé', () => {
  it('SMS : propose le dernier SMS demandé ici ou un renvoi, sans rien révéler', async () => {
    api(refused);
    const { user } = await smsStep();
    await submit(user);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Essayez une fois son code');
    expect(alert).toHaveTextContent('« Renvoyer le code »');
    expect(alert).not.toHaveTextContent(/quelqu’un|compte|autre personne/);
  });

  it('équipe : dit qu’un code de SMS ne marche pas ici', async () => {
    api(refused);
    const { user } = await open();
    await typePhone(user);
    await user.click(screen.getByRole('button', { name: TEAM }));
    await screen.findByLabelText(TEAM_LABEL);
    await submit(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('pas le code d’un SMS');
  });
});

describe('Blocage propre à chaque sorte de code', () => {
  it('un 429 sur le SMS n’empêche pas d’essayer le code de l’équipe', async () => {
    let tries = 0;
    api(() => (tries++ === 0 ? tooMany() : HttpResponse.json(exampleTokens)));
    const { user } = await smsStep();
    await submit(user);
    await waitFor(() => expect(screen.getByRole('button', { name: SUBMIT })).toBeDisabled());
    await user.click(screen.getByRole('button', { name: TEAM }));
    await screen.findByLabelText(TEAM_LABEL);
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
    await submit(user);
    await connected();
  });

  it('un 429 sur le code de l’équipe ne bloque ni le SMS ni son envoi', async () => {
    api(tooMany);
    const { user } = await open();
    await typePhone(user);
    await user.click(screen.getByRole('button', { name: TEAM }));
    await screen.findByLabelText(TEAM_LABEL);
    await submit(user);
    await waitFor(() => expect(screen.getByRole('button', { name: SUBMIT })).toBeDisabled());
    const send = screen.getByRole('button', { name: 'Recevoir un code par SMS' });
    expect(send).toBeEnabled();
    await user.click(send);
    await screen.findByLabelText(SMS_LABEL);
    expect(screen.getByRole('button', { name: SUBMIT })).toBeEnabled();
    expect(screen.queryByTestId('verify-wait')).not.toBeInTheDocument();
  });
});
