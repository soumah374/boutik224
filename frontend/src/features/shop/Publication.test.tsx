/** Mettre sa vitrine en ligne : ce qui manque, l'envoi, ses refus, et la suite (FE-049). */
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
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
    set: (next: object) => (current = { ...current, ...next }),
    activate: () => {
      state.set({ status: 'active' });
      return HttpResponse.json(current);
    },
  };
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })),
    http.get(MINE, () => HttpResponse.json(current)),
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
  const view = renderApp('/vitrine', { withSession: true });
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
    expect(within(card()).queryByRole('link')).not.toBeInTheDocument();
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
    answer(state, async () => {
      await delay(1500);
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
    expect(await screen.findByText('En ligne', { selector: 'p' }, { timeout: 5000 })).toBeVisible();
    expect(state.posts).toBe(1);
  }, 15000);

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
