/** Mettre sa vitrine en ligne : ce qui manque, l'envoi, ses refus, et la suite (FE-049). */
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { fakeClocks } from '../../test/clocks';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const MINE = `${API}/api/v1/shops/mine/`;
const ACTIVATE = `${API}/api/v1/shops/7/activate/`;
const SUBMIT = 'Mettre ma vitrine en ligne';
const DONE = 'Votre vitrine est en ligne';

const empty = { name: '', trades: [], quartier: null, commune: null, photos: [] };

/** Vitrine simulée : `set` change ce que le serveur sait ; `posts` compte les demandes. */
function account(initial: object = {}, role = 'pro') {
  let current: Record<string, unknown> = { ...exampleShop, ...initial };
  const state = {
    posts: 0,
    reads: 0,
    /** Coupure : la vitrine ne se lit plus. */
    down: false,
    set: (next: object) => (current = { ...current, ...next }),
    activate: () => {
      state.set({ status: 'active' });
      return HttpResponse.json(current);
    },
  };
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })),
    http.get(MINE, () => {
      state.reads++;
      return state.down ? HttpResponse.error() : HttpResponse.json(current);
    }),
    http.post(ACTIVATE, () => {
      state.posts++;
      return state.activate();
    }),
  );
  return state;
}

/** Réponse donnée à la demande de mise en ligne, après l'avoir comptée. */
const answer = (state: { posts: number }, respond: () => Response | Promise<Response>) =>
  server.use(
    http.post(ACTIVATE, () => {
      state.posts++;
      return respond();
    }),
  );
const fail = (code: string, status: number, details = {}, headers = {}) =>
  HttpResponse.json(apiError(code, 'x', details), { status, headers });

async function open() {
  // Les nouvelles tentatives des lectures n'attendent pas.
  const view = renderApp('/vitrine', { withSession: true, sleep: async () => undefined });
  await screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
  return { ...view, user: userEvent.setup() };
}
const card = () => screen.getByRole('region', { name: 'Mise en ligne' });
const submit = () => within(card()).getByRole('button', { name: SUBMIT });
const missing = () =>
  within(card())
    .queryAllByRole('listitem')
    .map((item) => [item.textContent, item.querySelector('a')?.getAttribute('href')]);
const done = () => screen.findByRole('heading', { name: DONE });

// Chargés d'avance : à froid et sous charge, un écran différé dépasse l'attente d'un test.
beforeAll(() => Promise.all([import('./ShopEditPage'), import('./ShopPage')]));

describe('ce qui manque', () => {
  it('une ligne par élément, menant au bon écran ; rien ne part', async () => {
    const state = account(empty);
    const { container } = renderApp('/vitrine', { withSession: true });
    await screen.findByRole('region', { name: 'Mise en ligne' });
    expect(
      screen.getByRole('heading', { name: 'Votre vitrine n’est pas encore en ligne' }),
    ).toBeInTheDocument();
    expect(missing()).toEqual([
      ['Donner un nom à la vitrine', '/vitrine/modifier'],
      ['Choisir un métier', '/vitrine/modifier'],
      ['Choisir un quartier', '/vitrine/modifier'],
      ['Ajouter une photo de présentation', '/vitrine/photos'],
    ]);
    expect(submit()).toBeDisabled();
    expect(submit()).toHaveAccessibleDescription(/Complétez d’abord ce qui manque/);
    fireEvent.click(submit());
    expect(state.posts).toBe(0);
    // Profil et référentiels arrivés : rien ne change plus pendant l'analyse.
    await act(() => delay(100));
    expect(await axe(container)).toHaveNoViolations();
  });

  it('vitrine complète : prête, avec le rappel de ce qui devient public', async () => {
    account();
    await open();
    expect(missing()).toEqual([]);
    expect(within(card()).getByText('Tout est prêt.')).toBeInTheDocument();
    expect(card()).toHaveTextContent(/tout le monde verra/);
    expect(card()).toHaveTextContent(/nom, description, métiers, quartier, horaires/);
    expect(card()).toHaveTextContent(/téléphone et WhatsApp/);
    expect(card()).toHaveTextContent(/position montre votre domicile/);
    expect(submit()).toBeEnabled();
    expect(card()).not.toHaveTextContent(/activ|bientôt/i);
  });

  it('remis en client sans photo : la photo manque, aucun ajout n’est proposé', async () => {
    account({ photos: [] }, 'client');
    await open();
    await waitFor(() => expect(card()).toHaveTextContent(/ne peut plus en ajouter/));
    // Le seul lien mène à l'équipe, pas à un ajout.
    expect(
      within(card())
        .getAllByRole('link')
        .map((link) => link.getAttribute('href')),
    ).toEqual(['/aide#contact']);
    expect(submit()).toBeDisabled();
  });

  it('remis en client, vitrine complète : il peut la mettre en ligne, et le lit', async () => {
    account({}, 'client');
    await open();
    expect(await screen.findByText(/la mettre en ligne et afficher son QR code/)).toBeVisible();
    expect(submit()).toBeEnabled();
  });
});

describe('mise en ligne', () => {
  it('confirmation qui prend le focus, page publique, QR, une seule demande', async () => {
    const state = account();
    const { user, container } = await open();
    await user.click(submit());
    expect(await done()).toHaveFocus();
    expect(state.posts).toBe(1);
    expect(screen.getByRole('link', { name: 'Voir la page publique' })).toHaveAttribute(
      'href',
      '/shops/7',
    );
    expect(screen.getByRole('link', { name: 'Afficher mon QR code' })).toHaveAttribute(
      'href',
      '/vitrine/qr',
    );
    expect(screen.getAllByRole('button', { name: 'Partager' })).toHaveLength(1);
    expect(screen.getByText('En ligne', { selector: 'p' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: SUBMIT })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('partage : celui du téléphone quand il existe', async () => {
    account();
    const share = vi.fn().mockResolvedValue(undefined);
    const { user } = await open();
    Object.defineProperty(navigator, 'share', { configurable: true, value: share });
    await user.click(submit());
    await done();
    await user.click(screen.getByRole('button', { name: 'Partager' }));
    expect(share).toHaveBeenCalledWith({
      title: 'Atelier Mariama',
      url: `${window.location.origin}/shops/7`,
    });
    Reflect.deleteProperty(navigator, 'share');
  });

  it('partage : sinon le lien est copié', async () => {
    account();
    const { user } = await open();
    await user.click(submit());
    await done();
    await user.click(screen.getByRole('button', { name: 'Partager' }));
    expect(await screen.findByText('Lien copié.')).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(`${window.location.origin}/shops/7`);
  });

  it('double appui : une seule demande, même en quittant puis en revenant', async () => {
    const state = account();
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    answer(state, async () => {
      await held;
      return state.activate();
    });
    const { user, back } = await open();
    const button = submit();
    act(() => {
      fireEvent.click(button);
      fireEvent.click(button);
    });
    await user.click(screen.getByRole('link', { name: 'Modifier ma vitrine' }));
    await screen.findByRole('heading', { name: 'Modifier ma vitrine' });
    await back();
    const again = await within(
      await screen.findByRole('region', { name: 'Mise en ligne' }),
    ).findByRole('button', { name: 'Mise en ligne…' });
    await user.click(again);
    release();
    expect(await screen.findByText('En ligne', { selector: 'p' })).toBeVisible();
    expect(state.posts).toBe(1);
  });

  it('réponse perdue alors qu’elle est en ligne : l’état est relu, aucune erreur', async () => {
    const state = account();
    answer(state, () => {
      state.activate();
      return HttpResponse.error();
    });
    const { user } = await open();
    await user.click(submit());
    await done();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(state.posts).toBe(1);
  });

  it('coupure avant l’envoi : message de réseau, et nouvel essai possible', async () => {
    const state = account();
    answer(state, () => HttpResponse.error());
    const { user } = await open();
    await user.click(submit());
    expect(await within(card()).findByRole('alert')).toHaveTextContent(/Pas de connexion/);
    answer(state, () => state.activate());
    await user.click(submit());
    await done();
    expect(state.posts).toBe(2);
  });

  it('erreur du serveur, vitrine non mise en ligne : dite', async () => {
    const state = account();
    answer(state, () => fail('server_error', 500));
    const { user } = await open();
    await user.click(submit());
    expect(await within(card()).findByRole('alert')).toHaveTextContent(/Réessayez/);
  });

  it('422 shop_incomplete : la liste dit ce qui manque', async () => {
    const state = account();
    answer(state, () => fail('shop_incomplete', 422, { missing: ['photo', 'quartier'] }));
    const { user } = await open();
    await user.click(submit());
    expect(await within(card()).findByRole('alert')).toHaveTextContent(/voyez la liste/);
    expect(missing()).toEqual([
      ['Choisir un quartier', '/vitrine/modifier'],
      ['Ajouter une photo de présentation', '/vitrine/photos'],
    ]);
    // Le serveur tranche : un nouvel essai reste possible.
    expect(submit()).toBeEnabled();
  });

  it('409 alors qu’elle est déjà en ligne : la confirmation', async () => {
    const state = account();
    answer(state, () => {
      state.activate();
      return fail('invalid_transition', 409);
    });
    const { user } = await open();
    await user.click(submit());
    await done();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('409 parce qu’elle a été suspendue : l’état le dit', async () => {
    const state = account();
    answer(state, () => {
      state.set({ status: 'suspended' });
      return fail('invalid_transition', 409);
    });
    const { user } = await open();
    await user.click(submit());
    expect(
      await screen.findByRole('heading', { name: 'Votre vitrine est suspendue' }),
    ).toBeInTheDocument();
  });

  it.each([
    ['invalid_transition', 409, {}, 'ne peut pas être mise en ligne dans son état actuel'],
    ['not_owner', 403, {}, "Vous n'êtes pas le propriétaire de cette vitrine."],
    ['account_disabled', 403, {}, 'Ce compte est désactivé.'],
    ['rate_limited', 429, { 'Retry-After': '120' }, 'Trop de demandes. Réessayez dans 2 minutes.'],
  ])('%s : un message juste', async (code, status, headers, message) => {
    const state = account();
    answer(state, () => fail(code, status, {}, headers));
    const { user } = await open();
    await user.click(submit());
    expect(await within(card()).findByRole('alert')).toHaveTextContent(message);
    expect(state.posts).toBe(1);
  });
});

describe('états de la vitrine', () => {
  it('en ligne : dit dans la fiche, qui garde la place du modèle', async () => {
    account({ status: 'active' });
    await open();
    expect(screen.getByText('En ligne', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByText('Tout le monde peut la voir.')).toBeInTheDocument();
    // Rien au-dessus de la fiche : la carte n'apparaît qu'avec la confirmation.
    expect(screen.queryByRole('region', { name: 'Mise en ligne' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: SUBMIT })).not.toBeInTheDocument();
  });

  it.each([
    ['suspended', 'Suspendue', 'Votre vitrine est suspendue', /adressez-vous à l’équipe/],
    ['closed', 'Fermée', 'Votre vitrine est fermée', /ne peut plus être modifiée/],
    [
      'registered',
      'Pas encore en ligne',
      'Votre vitrine n’est pas encore en ligne',
      /Vous seul la voyez/,
    ],
  ])('%s : dit simplement', async (status, chip, title, text) => {
    account({ status });
    await open();
    expect(screen.getByText(chip, { selector: 'p' })).toBeInTheDocument();
    const region = screen.getByRole('region', { name: 'Mise en ligne' });
    expect(within(region).getByRole('heading', { name: title })).toBeInTheDocument();
    expect(region).toHaveTextContent(text);
    expect(region).not.toHaveTextContent(/activ|bientôt/i);
    const waiting = status === 'registered';
    expect(Boolean(screen.queryByRole('button', { name: SUBMIT }))).toBe(waiting);
  });

  it('les photos et le QR code sont à portée ; pas de QR pour une vitrine fermée', async () => {
    account({ status: 'active' });
    await open();
    expect(screen.getByRole('link', { name: 'Photos de ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine/photos',
    );
    expect(screen.getByRole('link', { name: 'Mon QR code' })).toHaveAttribute(
      'href',
      '/vitrine/qr',
    );
  });

  it('fermée : ni QR code', async () => {
    account({ status: 'closed' });
    await open();
    expect(screen.queryByRole('link', { name: 'Mon QR code' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Photos de ma vitrine' })).toBeInTheDocument();
  });
});

const online = () => act(async () => void window.dispatchEvent(new Event('online')));

/** La vitrine passe en ligne, mais ni la réponse ni la relecture n'arrivent. */
async function lost() {
  const state = account();
  answer(state, () => {
    state.activate();
    state.down = true;
    return HttpResponse.error();
  });
  const view = await open();
  await view.user.click(submit());
  await screen.findByRole('heading', { name: 'Mise en ligne à vérifier' });
  return { state, ...view };
}

describe('réponse et relecture perdues', () => {
  it('rien n’est affirmé ni proposé à nouveau', async () => {
    const { state, container } = await lost();
    expect(card()).toHaveTextContent(/nous ne savons pas si votre vitrine est en ligne/);
    expect(container.querySelector('main')).not.toHaveTextContent(
      /pas encore en ligne|Vous seul la voyez|Tout le monde peut la voir/,
    );
    expect(screen.queryByRole('button', { name: SUBMIT })).not.toBeInTheDocument();
    expect(screen.getByText('À vérifier', { selector: 'p' })).toBeInTheDocument();
    expect(state.posts).toBe(1);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('pas de boucle : rien ne se relit tout seul tant que rien ne change', async () => {
    const { state } = await lost();
    const reads = state.reads;
    await act(() => delay(200));
    expect(state.reads).toBe(reads);
  });

  it.each(['online', 'focus'])('relit au retour (%s), puis dit en ligne', async (event) => {
    const { state } = await lost();
    state.down = false;
    await act(async () => {
      window.dispatchEvent(new Event(event));
    });
    expect(await done()).toBeInTheDocument();
    expect(state.posts).toBe(1);
  });

  it('« Vérifier » : encore coupé, il le dit ; puis le réseau revenu, en ligne', async () => {
    const { state, user } = await lost();
    await user.click(screen.getByRole('button', { name: 'Vérifier' }));
    expect(await screen.findByText(/Pas de connexion/)).toBeInTheDocument();
    state.down = false;
    await user.click(screen.getByRole('button', { name: 'Vérifier' }));
    expect(await done()).toBeInTheDocument();
  });

  it('la demande n’était pas passée : le bouton revient', async () => {
    const state = account();
    answer(state, () => {
      state.down = true;
      return HttpResponse.error();
    });
    const { user } = await open();
    await user.click(submit());
    await screen.findByRole('heading', { name: 'Mise en ligne à vérifier' });
    state.down = false;
    await online();
    expect(await screen.findByRole('button', { name: SUBMIT })).toBeEnabled();
  });

  it('en quittant la page puis en revenant, toujours à vérifier, et relu', async () => {
    const { state, user, back } = await lost();
    await user.click(screen.getByRole('link', { name: 'Modifier ma vitrine' }));
    await screen.findByRole('heading', { name: 'Modifier ma vitrine' });
    state.down = false;
    await back();
    expect(await screen.findByText('En ligne', { selector: 'p' })).toBeInTheDocument();
  });
});

describe('refus qui rend l’écran périmé', () => {
  it('422 : la vitrine est relue, la photo disparue compte', async () => {
    const state = account();
    answer(state, () => {
      state.set({ photos: [] });
      return fail('shop_incomplete', 422, { missing: ['photo'] });
    });
    const { user } = await open();
    await user.click(submit());
    await waitFor(() => expect(submit()).toBeDisabled());
  });
});

describe('remis en client, selon l’état de la vitrine', () => {
  const notice = () => screen.findByText(/n’est pas professionnel/);

  it.each([
    ['phone_verified', {}, /la mettre en ligne et afficher son QR code/],
    [
      'phone_verified',
      { photos: [] },
      /Sans photo de présentation.*ne peut pas être mise en ligne/,
    ],
    ['active', {}, /reste en ligne/],
    ['suspended', {}, /reste cachée du public tant qu’elle est suspendue/],
    ['closed', {}, /Vous pouvez encore en retirer/],
  ])('%s %j', async (status, patch, text) => {
    account({ status, ...patch }, 'client');
    await open();
    const shown = await notice();
    expect(shown).toHaveTextContent(text);
    if (status !== 'phone_verified') expect(shown).not.toHaveTextContent(/mettre en ligne/);
  });
});

describe('session à reconnecter', () => {
  afterEach(() => vi.restoreAllMocks());

  it('le bouton le dit', async () => {
    const state = account();
    const clocks = fakeClocks();
    answer(state, () => fail('invalid_token', 401));
    server.use(
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        clocks.advance(60_000);
        return HttpResponse.error();
      }),
    );
    const { user } = await open();
    await user.click(submit());
    expect(
      await within(card()).findByRole('button', { name: 'Se reconnecter' }),
    ).toBeInTheDocument();
  });
});

describe('mise en ligne à vérifier, vue depuis le QR code', () => {
  it('la page du QR code ne dit pas « pas encore en ligne »', async () => {
    const { user } = await lost();
    server.use(
      http.get(`${API}/api/v1/shops/7/qr/`, () =>
        HttpResponse.json({
          qr_url: 'https://boutik224.example/q/7.1.jeton/',
          public_url: 'https://boutik224.example/shops/7',
          version: 1,
          rotated_at: null,
        }),
      ),
    );
    await user.click(screen.getByRole('link', { name: 'Mon QR code' }));
    await screen.findByRole('heading', { level: 1, name: 'Mon QR code' });
    expect(
      await screen.findByText(/nous ne savons pas si votre vitrine est en ligne/),
    ).toBeVisible();
    expect(screen.getByRole('main')).not.toHaveTextContent(/pas encore|Mettez|mettez/);
  });
});

describe('réserves de la contre-revue', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });

  const visibility = (state: 'visible' | 'hidden') =>
    act(async () => {
      vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state);
      document.dispatchEvent(new Event('visibilitychange'));
    });

  it('de retour sur l’écran : relit ; écran caché : ne relit pas', async () => {
    const { state } = await lost();
    state.down = false;
    const reads = state.reads;
    await visibility('hidden');
    await act(() => delay(100));
    expect(state.reads).toBe(reads);
    await visibility('visible');
    expect(await done()).toBeInTheDocument();
  });

  it('« Vérifier » hors ligne : dit que le réseau manque encore', async () => {
    const { state, user } = await lost();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    await act(async () => void window.dispatchEvent(new Event('offline')));
    const reads = state.reads;
    await user.click(screen.getByRole('button', { name: 'Vérifier' }));
    expect(await within(card()).findByText(/Pas de connexion/)).toBeInTheDocument();
    expect(state.reads).toBe(reads);
  });

  it('403 sur une vitrine déjà lue : la page de refus la remplace', async () => {
    const state = account();
    answer(state, () => {
      server.use(http.get(MINE, () => fail('permission_denied', 403)));
      return fail('shop_incomplete', 422, { missing: ['photo'] });
    });
    const { user } = await open();
    await user.click(submit());
    expect(
      await screen.findByText('Cette page est réservée aux comptes professionnels.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Atelier Mariama' })).not.toBeInTheDocument();
  });

  const HELP = 'Aide et contact';

  it('suspendue : « adressez-vous à l’équipe » mène aux contacts', async () => {
    account({ status: 'suspended' });
    await open();
    expect(card()).toHaveTextContent('Votre vitrine est suspendue');
    expect(within(card()).getByRole('link', { name: HELP })).toHaveAttribute(
      'href',
      '/aide#contact',
    );
  });

  it('photo impossible : de même', async () => {
    account({ photos: [] }, 'client');
    await open();
    await screen.findByText(/votre compte ne peut plus en ajouter/);
    expect(within(card()).getByRole('link', { name: HELP })).toHaveAttribute(
      'href',
      '/aide#contact',
    );
  });
});
