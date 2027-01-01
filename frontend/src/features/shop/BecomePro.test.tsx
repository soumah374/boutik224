/** FE-030 : un client devient professionnel en créant sa vitrine (contrat de BE-068). */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const SHOPS = `${API}/api/v1/shops/`;
const MINE = `${API}/api/v1/shops/mine/`;
const PRESENT = 'Présenter mon activité';
const CONSENT = 'J’ai compris : je deviens professionnel et ces informations seront publiques.';

// Écrans chargés d'avance : le premier test n'attend pas leur transformation.
beforeAll(
  () =>
    Promise.all([
      import('./ShopCreatePage'),
      import('./ShopPage'),
      import('./VitrinesPage'),
      import('../profile/ProfilePage'),
    ]),
  30_000,
);

/** Serveur simulé : le rôle et la vitrine changent quand la création aboutit. */
function account(role = 'client', shop = false) {
  const state = { role, shop, meReads: 0, mineReads: 0, posts: [] as unknown[] };
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => {
      state.meReads++;
      return HttpResponse.json({ ...exampleProfile, role: state.role });
    }),
    http.get(MINE, () => {
      state.mineReads++;
      return state.shop
        ? HttpResponse.json(exampleShop)
        : HttpResponse.json(apiError('not_found', 'Aucune vitrine.'), { status: 404 });
    }),
  );
  /** Ce que fait le serveur quand il accepte la demande. */
  const accept = () => {
    state.shop = true;
    state.role = 'pro';
  };
  const onPost = (answer: () => Response | Promise<Response>) =>
    server.use(
      http.post(SHOPS, async ({ request }) => {
        state.posts.push(await request.json());
        return answer();
      }),
    );
  onPost(() => {
    accept();
    return HttpResponse.json(exampleShop, { status: 201 });
  });
  return { state, accept, onPost };
}

const nameField = () => screen.queryByLabelText('Nom de la vitrine');
const nav = () => screen.getByRole('navigation', { name: 'Navigation principale' });
const address = () => screen.getByTestId('location');

async function openForm() {
  const view = renderApp('/vitrine/nouvelle', { withSession: true });
  await screen.findByLabelText('Nom de la vitrine');
  return { ...view, user: userEvent.setup() };
}

type User = ReturnType<typeof userEvent.setup>;

async function fillAndAgree(user: User) {
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier Mariama');
  await user.click(screen.getByRole('checkbox', { name: CONSENT }));
}

const create = (user: User) => user.click(screen.getByRole('button', { name: 'Créer ma vitrine' }));

describe('« Présenter mon activité » : avant de créer', () => {
  it('dit ce que cela change, ce qui sera public, sans validation, puis ouvre le formulaire', async () => {
    account();
    const { container } = await openForm();
    expect(screen.getByRole('heading', { level: 1, name: PRESENT })).toBeInTheDocument();
    const text = container.querySelector('main')!.textContent;
    expect(text).toMatch(/page publique/);
    expect(text).toMatch(/annonces/);
    expect(text).toMatch(/fidélité/);
    expect(text).toMatch(/devient professionnel dès la création, sans validation/);
    expect(text).toMatch(/pas encore visible du public/);
    expect(text).toMatch(/Vous la mettrez en ligne quand elle sera prête/);
    expect(text).toMatch(/il faudra un métier, un quartier et une photo de présentation/);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('l’accord, obligatoire, est lié à tout ce qui sera public', async () => {
    account();
    await openForm();
    const box = screen.getByRole('checkbox', { name: CONSENT });
    expect(box).toBeRequired();
    for (const part of [
      /pas encore visible du public/,
      /nom/,
      /description/,
      /métiers/,
      /quartier/,
      /horaires/,
      /téléphone et WhatsApp/,
      /position, si vous la donnez/,
      /photos et réalisations/,
      /chez vous.+domicile/,
      /numéro de votre compte n’est pas affiché, sauf si vous le saisissez ici/,
    ]) {
      expect(box).toHaveAccessibleDescription(part);
    }
  });

  it('sans accord coché : rien n’est envoyé, la case est signalée et reçoit le focus', async () => {
    const { state } = account();
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    await create(user);
    const box = screen.getByRole('checkbox', { name: CONSENT });
    await waitFor(() => expect(box).toHaveFocus());
    expect(box).toHaveAttribute('aria-invalid', 'true');
    expect(box).toHaveAccessibleDescription(/Cochez la case pour créer votre vitrine\./);
    expect(state.posts).toHaveLength(0);

    await user.click(box);
    expect(box).not.toHaveAttribute('aria-invalid');
    await create(user);
    await waitFor(() => expect(state.posts).toHaveLength(1));
    expect(state.posts[0]).toEqual({ name: 'Atelier' });
  });

  it('un champ en erreur passe avant la case, les deux sont signalés', async () => {
    account();
    const { user } = await openForm();
    await create(user);
    await waitFor(() => expect(screen.getByLabelText('Nom de la vitrine')).toHaveFocus());
    expect(screen.getByRole('checkbox', { name: CONSENT })).toHaveAttribute('aria-invalid', 'true');
  });

  it('un professionnel sans vitrine n’a pas la présentation, mais accepte aussi le public', async () => {
    account('pro');
    await openForm();
    expect(screen.getByRole('heading', { level: 1, name: 'Créer ma vitrine' })).toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: CONSENT })).not.toBeInTheDocument();
    expect(screen.queryByText(/devient professionnel/)).not.toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /J’ai compris/ })).not.toBeChecked();
  });
});

describe('après la création', () => {
  it('relit le profil, affiche les menus du professionnel et mène vers les photos, sans reconnexion', async () => {
    const { state } = account();
    const { user, services } = await openForm();
    const session = services.tokens.sessionId();
    const reads = state.meReads;
    await fillAndAgree(user);
    await create(user);

    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(address()).toHaveTextContent(/^\/vitrine$/);
    expect(
      await screen.findByText(/Votre compte est maintenant professionnel/),
    ).toBeInTheDocument();
    expect(await screen.findByText(/pas encore visible du public/)).toBeInTheDocument();
    expect(
      await screen.findByText(
        /ajoutez une photo de présentation, puis mettez votre vitrine en ligne/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ajouter une photo' })).toHaveAttribute(
      'href',
      '/vitrine/photos',
    );
    expect(within(nav()).getByRole('link', { name: 'Vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    await waitFor(() => expect(state.meReads).toBeGreaterThan(reads));
    expect(services.tokens.sessionId()).toBe(session);
    expect(screen.queryByText(/n’est pas professionnel/)).not.toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: 'Profil' }));
    expect(await screen.findByText('Professionnel')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ma vitrine' })).toHaveAttribute('href', '/vitrine');
  });

  it('le rôle est professionnel même si la relecture du profil échoue', async () => {
    const { accept, onPost } = account();
    const { user } = await openForm();
    onPost(() => {
      accept();
      server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.error()));
      return HttpResponse.json(exampleShop, { status: 201 });
    });
    await fillAndAgree(user);
    await create(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(
      await screen.findByText(/Votre compte est maintenant professionnel/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Profil' }));
    expect(await screen.findByText('Professionnel', {}, { timeout: 5000 })).toBeInTheDocument();
  });

  it('le bandeau est annoncé : son texte arrive dans une zone déjà en place', async () => {
    account();
    const { user } = await openForm();
    await fillAndAgree(user);
    const announced: string[] = [];
    const observer = new MutationObserver((records) => {
      for (const { target } of records) {
        if (target instanceof HTMLElement && target.getAttribute('role') === 'status') {
          announced.push(target.textContent ?? '');
        }
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
    await create(user);
    await waitFor(() => expect(announced.join()).toMatch(/Votre vitrine est créée/));
    observer.disconnect();
  });

  it('un double appui ne demande qu’une création', async () => {
    const { state, accept, onPost } = account();
    onPost(async () => {
      await delay(200);
      accept();
      return HttpResponse.json(exampleShop, { status: 201 });
    });
    const { user } = await openForm();
    await fillAndAgree(user);
    await user.dblClick(screen.getByRole('button', { name: 'Créer ma vitrine' }));
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(state.posts).toHaveLength(1);
  });
});

describe('réponse perdue', () => {
  it.each([
    ['coupure', () => HttpResponse.error()],
    ['erreur du serveur', () => new HttpResponse('<html>', { status: 502 })],
  ])('%s après la création : mène à la vitrine, sans erreur', async (_name, answer) => {
    const { state, accept, onPost } = account();
    onPost(() => {
      accept();
      return answer();
    });
    const { user } = await openForm();
    await fillAndAgree(user);
    await create(user);
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(
      await screen.findByText(/Votre compte est maintenant professionnel/),
    ).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(within(nav()).getByRole('link', { name: 'Vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    expect(state.posts).toHaveLength(1);
  });

  it('vitrine non créée : l’erreur est dite, la saisie et l’accord restent', async () => {
    const { onPost } = account();
    onPost(() => HttpResponse.error());
    const { user } = await openForm();
    await fillAndAgree(user);
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('Pas de connexion');
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier Mariama');
    expect(screen.getByRole('checkbox', { name: CONSENT })).toBeChecked();
  });

  it('vérification impossible : l’erreur est dite ; un nouvel essai mène à la vitrine (409)', async () => {
    const { state, onPost } = account();
    const { user } = await openForm();
    onPost(() => {
      server.use(http.get(MINE, () => HttpResponse.error()));
      return HttpResponse.error();
    });
    await fillAndAgree(user);
    await create(user);
    // La vérification est une lecture : le client la retente avant de renoncer.
    expect(await screen.findByRole('alert', {}, { timeout: 5000 })).toHaveTextContent(
      'Pas de connexion',
    );

    state.role = 'pro';
    server.use(http.get(MINE, () => HttpResponse.json(exampleShop)));
    onPost(() => HttpResponse.json(apiError('shop_exists', 'x'), { status: 409 }));
    const reads = state.meReads;
    await create(user);
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(await screen.findByText('Vous avez déjà une vitrine : la voici.')).toBeInTheDocument();
    await waitFor(() => expect(state.meReads).toBeGreaterThan(reads));
    await waitFor(() =>
      expect(within(nav()).getByRole('link', { name: 'Vitrine' })).toHaveAttribute(
        'href',
        '/vitrine',
      ),
    );
  });
});

/**
 * Vitrine inconnue à l’ouverture, réponse perdue, puis retrouvée. `after` règle ce que le serveur
 * dit ensuite du compte.
 */
async function lostWithUnknownShop(after: 'pro' | 'client' | 'unreadable') {
  const api = account();
  server.use(
    http.get(MINE, () => HttpResponse.json(apiError('server_error', 'x'), { status: 500 })),
  );
  const view = await openForm();
  let reads = 0;
  api.onPost(() => {
    reads = api.state.meReads;
    if (after === 'pro') api.accept();
    api.state.shop = true;
    server.use(http.get(MINE, () => HttpResponse.json(exampleShop)));
    if (after === 'unreadable') {
      server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.error()));
    }
    return HttpResponse.error();
  });
  await fillAndAgree(view.user);
  await create(view.user);
  await screen.findByText('Vous avez déjà une vitrine : la voici.', {}, { timeout: 5000 });
  return { ...view, ...api, readSince: () => api.state.meReads - reads };
}

const NOT_PRO = /n’est pas professionnel/;

describe('vitrine inconnue à l’ouverture puis réponse perdue (B1)', () => {
  it('devenu professionnel : profil relu, aucun avertissement, ajout possible', async () => {
    const { user, readSince } = await lostWithUnknownShop('pro');
    await waitFor(() => expect(readSince()).toBeGreaterThan(0));
    await act(() => delay(100));
    expect(screen.queryByText(NOT_PRO)).not.toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Gérer mes réalisations' }));
    expect(
      await screen.findByRole('heading', { name: 'Ajouter une réalisation' }),
    ).toBeInTheDocument();
    expect(screen.queryByText(NOT_PRO)).not.toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Profil' }));
    expect(await screen.findByText('Professionnel')).toBeInTheDocument();
  });

  it('remis en client : le serveur le dit, il le lit', async () => {
    const { readSince } = await lostWithUnknownShop('client');
    expect(await screen.findByText(NOT_PRO)).toBeInTheDocument();
    expect(readSince()).toBeGreaterThan(0);
    expect(screen.queryByText(/maintenant professionnel/)).not.toBeInTheDocument();
  });

  it('profil illisible : rien n’est affirmé du compte', async () => {
    const { user } = await lostWithUnknownShop('unreadable');
    await act(() => delay(100));
    expect(screen.queryByText(NOT_PRO)).not.toBeInTheDocument();
    expect(screen.queryByText(/maintenant professionnel/)).not.toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Profil' }));
    await screen.findByRole('alert', {}, { timeout: 5000 });
    expect(screen.queryByText('Client')).not.toBeInTheDocument();
  });
});

it('vérification en échec elle aussi : « Ma vitrine » par le profil dit le rôle du serveur', async () => {
  const { state, accept, onPost } = account();
  // 500 : la lecture à l'ouverture échoue, puis la vérification.
  server.use(
    http.get(MINE, () => HttpResponse.json(apiError('server_error', 'x'), { status: 500 })),
  );
  const { user } = await openForm();
  onPost(() => {
    accept();
    return HttpResponse.error();
  });
  await fillAndAgree(user);
  await create(user);
  // La vérification est une lecture : le client la retente avant de renoncer.
  await screen.findByRole('alert', {}, { timeout: 5000 });
  server.use(http.get(MINE, () => HttpResponse.json(exampleShop)));
  await user.click(screen.getByRole('link', { name: 'Profil' }));
  await user.click(await screen.findByRole('link', { name: 'Ma vitrine' }, { timeout: 5000 }));
  await screen.findByRole('heading', { name: 'Atelier Mariama' }, { timeout: 5000 });
  await act(() => delay(100));
  expect(screen.queryByText(NOT_PRO)).not.toBeInTheDocument();
  expect(state.posts).toHaveLength(1);
});

const HIDDEN = /pas (encore )?visible du public/;

describe('« Ma vitrine » d’un client sans vitrine : texte propre à cet écran', () => {
  it('court, sans renvoyer à un champ ni à une saisie, « pas encore visible » une seule fois', async () => {
    account();
    const { container } = renderApp('/vitrine', { withSession: true });
    await screen.findByRole('heading', { level: 1, name: PRESENT });
    const text = container.querySelector('main')!.textContent!;
    expect(text.match(/pas encore visible/g)).toHaveLength(1);
    expect(text).toMatch(/vous la mettrez en ligne/);
    expect(text).toMatch(/annonces/);
    expect(text).toMatch(/fidélité/);
    expect(text).toMatch(/sans validation/);
    expect(text).not.toMatch(/saisissez ici|y avez mis|activation/);
  });
});

describe('bandeau « Vous avez déjà une vitrine »', () => {
  const show = async (status: string) => {
    account('pro', true);
    server.use(http.get(MINE, () => HttpResponse.json({ ...exampleShop, status })));
    renderApp('/vitrine/nouvelle', { withSession: true });
    const banner = await screen.findByText('Vous avez déjà une vitrine : la voici.');
    await act(() => delay(50));
    return banner.parentElement!;
  };

  it.each(['registered', 'phone_verified'])('%s : pas encore visible, mise en ligne', async (s) => {
    const banner = await show(s);
    expect(banner).toHaveTextContent(/pas encore visible du public\./);
  });

  it.each(['suspended', 'closed'])('%s : pas visible, sans rien promettre', async (s) => {
    const banner = await show(s);
    expect(banner).toHaveTextContent(HIDDEN);
    expect(banner).not.toHaveTextContent('bientôt');
  });

  it('active : rien à ajouter', async () => {
    expect(await show('active')).not.toHaveTextContent(HIDDEN);
  });
});

it('vitrine absente à l’ouverture, réponse perdue, profil illisible : « créée », sans plus', async () => {
  const { accept, onPost } = account();
  const { user } = await openForm();
  onPost(() => {
    accept();
    server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.error()));
    return HttpResponse.error();
  });
  await fillAndAgree(user);
  await create(user);
  expect(
    await screen.findByText(/Votre vitrine est créée/, {}, { timeout: 5000 }),
  ).toHaveTextContent(/pas encore visible du public/);
  expect(screen.queryByText(/maintenant professionnel/)).not.toBeInTheDocument();
  expect(screen.queryByText(NOT_PRO)).not.toBeInTheDocument();
});

const forbidden = (reason: string) => () =>
  HttpResponse.json(apiError('not_professional', 'Refusé.', { reason }), { status: 403 });

describe('comptes refusés par le serveur', () => {
  it.each([
    ['removed_by_admin', /L’équipe .+ a remis ce compte en client/],
    ['team', /compte de l’équipe .+ ne peut pas ouvrir de vitrine/],
    ['ambassador', /compte ambassadeur ne peut pas ouvrir de vitrine/],
    ['autre', /Ce compte ne peut pas créer de vitrine/],
  ])('403 not_professional (%s) : message juste et issues', async (reason, message) => {
    const { onPost } = account();
    onPost(forbidden(reason));
    const { user, container } = await openForm();
    await fillAndAgree(user);
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(nameField()).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: 'Voir mon profil' })).toHaveAttribute(
      'href',
      '/profil',
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it('403 account_disabled', async () => {
    const { onPost } = account();
    onPost(() => HttpResponse.json(apiError('account_disabled', 'x'), { status: 403 }));
    const { user } = await openForm();
    await fillAndAgree(user);
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('Ce compte est désactivé');
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toBeInTheDocument();
    expect(nameField()).not.toBeInTheDocument();
  });

  it('429 : dit le délai, garde la saisie et l’accord', async () => {
    const { onPost } = account();
    onPost(() =>
      HttpResponse.json(apiError('rate_limited', 'x', { retry_after: 1800 }), {
        status: 429,
        headers: { 'Retry-After': '1800' },
      }),
    );
    const { user } = await openForm();
    await fillAndAgree(user);
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Trop de demandes. Réessayez dans 30 minutes.',
    );
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier Mariama');
    expect(screen.getByRole('checkbox', { name: CONSENT })).toBeChecked();
  });
});

describe('rôle connu suffisant : dit avant toute saisie', () => {
  it.each([
    ['ambassador', /compte ambassadeur ne peut pas ouvrir de vitrine/],
    ['moderator', /compte de l’équipe .+ ne peut pas ouvrir de vitrine/],
    ['admin', /compte de l’équipe .+ ne peut pas ouvrir de vitrine/],
  ])('rôle %s', async (role, message) => {
    account(role);
    const { container } = renderApp('/vitrine/nouvelle', { withSession: true });
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('sur « Ma vitrine » aussi, sans invitation à créer', async () => {
    account('ambassador');
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByText(/compte ambassadeur ne peut pas/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: PRESENT })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Créer ma vitrine' })).not.toBeInTheDocument();
  });
});

describe('points d’entrée', () => {
  it('profil d’un client sans vitrine : « Présenter mon activité »', async () => {
    account();
    renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('link', { name: PRESENT })).toHaveAttribute(
      'href',
      '/vitrine/nouvelle',
    );
    expect(screen.queryByRole('link', { name: 'Ma vitrine' })).not.toBeInTheDocument();
  });

  it('profil : pas d’invitation tant qu’on ignore si une vitrine existe', async () => {
    account('client', true);
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.get(MINE, async () => {
        await held;
        return HttpResponse.json(exampleShop);
      }),
    );
    renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    expect(screen.queryByRole('link', { name: PRESENT })).not.toBeInTheDocument();
    release();
    expect(await screen.findByRole('link', { name: 'Ma vitrine' })).toBeInTheDocument();
  });

  it.each(['ambassador', 'moderator'])('profil %s : aucune invitation', async (role) => {
    const { state } = account(role);
    renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    await waitFor(() => expect(state.mineReads).toBe(1));
    expect(screen.queryByRole('link', { name: PRESENT })).not.toBeInTheDocument();
  });

  it('« Ma vitrine » d’un client sans vitrine : présentation puis création', async () => {
    account();
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByRole('heading', { level: 1, name: PRESENT })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('link', { name: 'Créer ma vitrine' }));
    expect(await screen.findByLabelText('Nom de la vitrine')).toBeInTheDocument();
  });

  it('page des vitrines, client connecté', async () => {
    const { state } = account();
    renderApp('/vitrines', { withSession: true });
    expect(await screen.findByRole('link', { name: PRESENT })).toHaveAttribute(
      'href',
      '/vitrine/nouvelle',
    );
    expect(state.mineReads).toBe(0);
  });

  it('visiteur : passe par la connexion et revient à la création', async () => {
    account();
    renderApp('/vitrines');
    await userEvent.click(await screen.findByRole('link', { name: PRESENT }));
    expect(await screen.findByLabelText('Numéro de téléphone')).toBeInTheDocument();
    expect(address()).toHaveTextContent(/^\/connexion$/);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Numéro de téléphone'), '622 12 34 56');
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    await user.type(await screen.findByLabelText('Code reçu par SMS'), '048213');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    expect(await screen.findByLabelText('Nom de la vitrine')).toBeInTheDocument();
    expect(address()).toHaveTextContent(/^\/vitrine\/nouvelle$/);
  });
});

describe('remis en client avec sa vitrine (m4)', () => {
  it('une page publique ne demande pas la vitrine', async () => {
    const { state } = account('client', true);
    renderApp('/shops/7', { withSession: true });
    server.use(http.get(`${API}/api/v1/shops/7/`, () => HttpResponse.json(exampleShop)));
    await act(() => delay(100));
    expect(state.mineReads).toBe(0);
  });

  it('le profil mène à la vitrine, puis le menu aussi', async () => {
    account('client', true);
    renderApp('/profil', { withSession: true });
    const link = await screen.findByRole('link', { name: 'Ma vitrine' });
    expect(link).toHaveAttribute('href', '/vitrine');
    expect(screen.queryByRole('link', { name: PRESENT })).not.toBeInTheDocument();
    expect(within(nav()).getByRole('link', { name: 'Vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
  });

  it('« Ma vitrine » explique que les photos ne sont plus possibles', async () => {
    account('client', true);
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(
      await screen.findByText(/n’est pas professionnel : vous ne pouvez pas ajouter de photos/),
    ).toBeInTheDocument();
  });

  it('vitrine fermée : l’avertissement ne propose pas de la modifier', async () => {
    account('client', true);
    server.use(http.get(MINE, () => HttpResponse.json({ ...exampleShop, status: 'closed' })));
    renderApp('/vitrine', { withSession: true });
    const warning = await screen.findByText(NOT_PRO);
    expect(warning).not.toHaveTextContent('modifier');
  });

  it('les réalisations : pas d’ajout, l’explication à la place', async () => {
    account('client', true);
    renderApp('/vitrine/realisations', { withSession: true });
    expect(await screen.findByText(/vous ne pouvez pas ajouter de photos/)).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { name: 'Ajouter une réalisation' }),
    ).not.toBeInTheDocument();
  });

  it('un professionnel ne voit pas cette explication', async () => {
    account('pro', true);
    renderApp('/vitrine/realisations', { withSession: true });
    expect(
      await screen.findByRole('heading', { name: 'Ajouter une réalisation' }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/vous ne pouvez pas ajouter de photos/)).not.toBeInTheDocument();
  });
});
