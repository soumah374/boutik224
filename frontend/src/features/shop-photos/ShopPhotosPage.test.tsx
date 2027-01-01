/** Photos de présentation : envoyer, rattacher, ordonner, retirer (FE-049). */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import { allMediaHandlers, MEDIA_ID } from '../media/mediaMocks';

const MINE = `${API}/api/v1/shops/mine/`;
const PHOTOS = `${API}/api/v1/shops/7/photos/`;

const photo = (id: number, key = `media-${id}`) => ({
  id,
  key,
  images: Object.fromEntries(
    [200, 600, 1200].map((width) => [
      width,
      { url: `https://media.example/${id}/${width}.webp`, width, height: width },
    ]),
  ),
});
type Photo = ReturnType<typeof photo>;
const photos = (n: number) => Array.from({ length: n }, (_, i) => photo(i + 1));
const fail = (code: string, status: number, details = {}) =>
  HttpResponse.json(apiError(code, 'x', details), { status });

/** Vitrine simulée ; `calls` retient ce qui a été écrit. */
function shop(initial: Photo[], status = 'phone_verified') {
  let list = initial;
  const calls: [string, unknown?][] = [];
  const link = { down: false, reads: 0 };
  const attach = (mediaId: string) => {
    const known = list.find((item) => item.key === mediaId);
    const added = known ?? photo(9, mediaId);
    if (!known) list = [...list, added];
    return HttpResponse.json(added, { status: known ? 200 : 201 });
  };
  server.use(
    http.get(MINE, () => {
      link.reads++;
      return link.down
        ? HttpResponse.error()
        : HttpResponse.json({ ...exampleShop, status, photos: list });
    }),
    http.post(PHOTOS, async ({ request }) => {
      const body = (await request.json()) as { media_id: string };
      calls.push(['POST', body]);
      return attach(body.media_id);
    }),
    http.put(`${PHOTOS}order/`, async ({ request }) => {
      const { ids } = (await request.json()) as { ids: number[] };
      calls.push(['PUT', ids]);
      list = ids.map((id) => list.find((item) => item.id === id)!);
      return HttpResponse.json({ results: list });
    }),
    http.delete(`${PHOTOS}:id/`, ({ params }) => {
      calls.push([`DELETE ${String(params.id)}`]);
      list = list.filter(({ id }) => id !== Number(params.id));
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return {
    calls,
    link,
    attach,
    set: (next: Photo[]) => (list = next),
  };
}

const role = (value: string) =>
  http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: value }));

beforeEach(() => server.use(...referentialHandlers, ...allMediaHandlers(), role('pro')));

const button = (name: string | RegExp) => screen.getByRole('button', { name });
const noButton = (name: string | RegExp) => screen.queryByRole('button', { name });
const list = () => screen.getByRole('list', { name: 'Vos photos de présentation' });
const items = () => within(list()).getAllByRole('listitem');
const sources = () => items().map((item) => item.querySelector('img')?.getAttribute('src'));
const src = (id: number) => `https://media.example/${id}/600.webp`;

async function open() {
  // Les nouvelles tentatives des lectures n'attendent pas.
  const view = renderApp('/vitrine/photos', { withSession: true, sleep: async () => undefined });
  await screen.findByRole('heading', { level: 1, name: 'Photos de ma vitrine' });
  return { ...view, user: userEvent.setup({ applyAccept: false }) };
}
async function upload(user: ReturnType<typeof userEvent.setup>) {
  await user.upload(
    await screen.findByLabelText('Choisir une photo'),
    new File([new Uint8Array(2000)], 'p.jpg', { type: 'image/jpeg' }),
  );
}
const slow = { timeout: 5000 };

describe('la page', () => {
  it('redirige vers la connexion sans session', async () => {
    renderApp('/vitrine/photos');
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('à l’ouverture, sans doute : aucune annonce, et le focus ne va pas au titre', async () => {
    shop(photos(2));
    await open();
    await screen.findByText('2 photos sur 10');
    expect(screen.queryByText(/Vérification faite/)).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).not.toHaveFocus();
  });

  it('squelette, puis miniatures, couverture dite clairement, compteur, sans violation axe', async () => {
    shop(photos(2));
    const { container } = renderApp('/vitrine/photos', { withSession: true });
    expect(
      await screen.findByRole('status', { name: 'Chargement des photos' }),
    ).toBeInTheDocument();
    await screen.findByText('2 photos sur 10');
    expect(sources()).toEqual([src(1), src(2)]);
    expect(within(items()[0]!).getByRole('img')).toHaveAttribute('loading', 'lazy');
    expect(within(items()[0]!).getByRole('img')).toHaveAttribute(
      'srcset',
      expect.stringContaining('/200.webp 200w'),
    );
    expect(screen.getByRole('img', { name: 'Photo de présentation 2' })).toBeInTheDocument();
    expect(within(items()[0]!).getByText('Couverture')).toBeInTheDocument();
    expect(within(items()[1]!).queryByText('Couverture')).not.toBeInTheDocument();
    expect(screen.getByText(/La première est la couverture/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    expect(screen.getByRole('link', { name: 'Continuer vers la mise en ligne' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    // Profil arrivé : rien ne change plus pendant l'analyse.
    await act(() => delay(100));
    expect(await axe(container)).toHaveNoViolations();
  });

  it('aucune photo : invite à en ajouter une, sans lien vers la suite', async () => {
    shop([]);
    await open();
    expect(await screen.findByText(/Aucune photo pour l’instant/)).toBeInTheDocument();
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Continuer/ })).not.toBeInTheDocument();
  });

  it('vitrine en ligne : pas de « Continuer vers la mise en ligne »', async () => {
    shop(photos(2), 'active');
    await open();
    await screen.findByText('2 photos sur 10');
    expect(screen.queryByRole('link', { name: /Continuer/ })).not.toBeInTheDocument();
  });

  it('sans vitrine : invite à la créer', async () => {
    renderApp('/vitrine/photos', { withSession: true });
    expect(await screen.findByRole('link', { name: 'Créer ma vitrine' })).toBeInTheDocument();
  });

  it('erreur du serveur : Réessayer', async () => {
    let n = 0;
    server.use(
      http.get(MINE, () =>
        ++n === 1
          ? fail('server_error', 500)
          : HttpResponse.json({ ...exampleShop, photos: photos(1) }),
      ),
    );
    const { user } = await open();
    await screen.findByRole('alert');
    await user.click(button('Réessayer'));
    expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
  });

  it('à 10 photos, l’envoi est remplacé par un message de limite', async () => {
    shop(photos(10));
    await open();
    expect(await screen.findByText(/Limite de 10 photos atteinte/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
  });

  it('compte remis en client : ni ajout ni capture, retrait et ordre restent', async () => {
    server.use(role('client'));
    shop(photos(2));
    await open();
    expect(
      await screen.findByText(/vous pouvez retirer et réordonner vos photos, pas en ajouter/),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
    expect(button('Retirer la photo 1')).toBeEnabled();
    expect(button('Descendre la photo 1')).toBeEnabled();
  });

  it('vitrine fermée : seul le retrait reste', async () => {
    shop(photos(2), 'closed');
    await open();
    expect(await screen.findByText(/seulement retirer des photos/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
    expect(noButton('Descendre la photo 1')).not.toBeInTheDocument();
    expect(button('Retirer la photo 1')).toBeEnabled();
    expect(screen.queryByRole('link', { name: /Continuer/ })).not.toBeInTheDocument();
  });
});

describe('ajouter une photo', () => {
  it('une fois envoyée, elle est rattachée par son media_id, sans autre geste', async () => {
    const api = shop(photos(1));
    const { user } = await open();
    await screen.findByText('1 photo sur 10');
    await upload(user);
    expect(await screen.findByText('2 photos sur 10', {}, slow)).toBeInTheDocument();
    expect(api.calls).toEqual([['POST', { media_id: MEDIA_ID }]]);
    expect(screen.getByText('Photo ajoutée à votre vitrine.').closest('[role="status"]')).not.toBe(
      null,
    );
    expect(screen.queryByText(/pas encore disponible/)).not.toBeInTheDocument();
    // Prêt pour la suivante.
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
  });

  it('rattachement échoué : la photo envoyée est gardée, « Réessayer » sans la renvoyer', async () => {
    const api = shop([]);
    let tries = 0;
    let grants = 0;
    server.use(
      http.post(PHOTOS, async ({ request }) => {
        const body = (await request.json()) as { media_id: string };
        api.calls.push(['POST', body]);
        return ++tries === 1 ? fail('rate_limited', 429) : api.attach(body.media_id);
      }),
    );
    const { user, services } = await open();
    expect(services).toBeDefined();
    server.events.on('request:start', ({ request }) => {
      if (request.url.endsWith('/media/upload-url/')) grants++;
    });
    await upload(user);
    expect(await screen.findByRole('alert', {}, slow)).toHaveTextContent(/Réessayez/);
    expect(screen.getByRole('img', { name: 'Photo envoyée' })).toBeInTheDocument();
    await user.click(button('Réessayer l’ajout'));
    expect(await screen.findByText('1 photo sur 10', {}, slow)).toBeInTheDocument();
    expect(api.calls).toHaveLength(2);
    expect(grants).toBe(1);
    server.events.removeAllListeners();
  });

  it('réponse perdue alors que la photo est rattachée : ni erreur ni doublon', async () => {
    const api = shop([]);
    server.use(
      http.post(PHOTOS, async ({ request }) => {
        const body = (await request.json()) as { media_id: string };
        api.calls.push(['POST', body]);
        api.attach(body.media_id);
        return HttpResponse.error();
      }),
    );
    const { user } = await open();
    await upload(user);
    expect(await screen.findByText('1 photo sur 10', {}, slow)).toBeInTheDocument();
    expect(items()).toHaveLength(1);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(api.calls).toHaveLength(1);
  });

  it('pendant l’ajout : un état annoncé, le choix d’une autre photo attend', async () => {
    const api = shop([]);
    server.use(
      http.post(PHOTOS, async () => {
        await delay(300);
        return api.attach(MEDIA_ID);
      }),
    );
    const { user } = await open();
    await upload(user);
    expect(await screen.findByText('Ajout à votre vitrine…', {}, slow)).toBeInTheDocument();
    expect(button('Changer de photo')).toBeDisabled();
    expect(await screen.findByText('1 photo sur 10', {}, slow)).toBeInTheDocument();
  });

  it.each([
    ['media_failed', 422],
    ['media_not_found', 404],
  ])('%s : la photo est inutilisable, on en choisit une autre', async (code, status) => {
    shop([]);
    server.use(http.post(PHOTOS, () => fail(code, status)));
    const { user } = await open();
    await upload(user);
    expect(await screen.findByRole('alert', {}, slow)).toHaveTextContent(
      'Cette photo n’a pas pu être utilisée. Choisissez-en une autre.',
    );
    expect(noButton('Réessayer l’ajout')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
  });

  it.each([
    ['media_not_ready', 409, /encore en préparation/],
    ['photo_limit', 400, /limite de 10 photos/],
  ])('%s : la photo attend, avec un nouvel essai', async (code, status, message) => {
    shop([]);
    server.use(http.post(PHOTOS, () => fail(code, status)));
    const { user } = await open();
    await upload(user);
    expect(await screen.findByRole('alert', {}, slow)).toHaveTextContent(message);
    expect(button('Réessayer l’ajout')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Photo envoyée' })).toBeInTheDocument();
  });

  it('remis en client entre-temps (403) : dit, et l’ajout disparaît', async () => {
    shop([]);
    let demoted = false;
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        HttpResponse.json({ ...exampleProfile, role: demoted ? 'client' : 'pro' }),
      ),
      http.post(PHOTOS, () => {
        demoted = true;
        return fail('not_professional', 403, { reason: 'removed_by_admin' });
      }),
    );
    const { user } = await open();
    await upload(user);
    expect(await screen.findByRole('alert', {}, slow)).toHaveTextContent(
      'la photo n’a pas été ajoutée',
    );
    expect(await screen.findByText(/pas en ajouter/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
  });
});

describe('ordre', () => {
  it('au clavier : déplacer, la couverture suit, puis enregistrer', async () => {
    const api = shop(photos(3));
    const { user } = await open();
    await screen.findByText('3 photos sur 10');
    button('Monter la photo 3').focus();
    await user.keyboard('{Enter}');
    expect(button('Monter la photo 2')).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(button('Descendre la photo 1')).toHaveFocus();
    expect(sources()).toEqual([src(3), src(1), src(2)]);
    expect(within(items()[0]!).getByText('Couverture')).toBeInTheDocument();
    expect(screen.getByText(/pas encore enregistré/)).toBeInTheDocument();
    expect(api.calls).toEqual([]);
    await user.click(button('Enregistrer l’ordre'));
    expect(await screen.findByText('Ordre enregistré.')).toBeInTheDocument();
    expect(api.calls).toEqual([['PUT', [3, 1, 2]]]);
    expect(sources()).toEqual([src(3), src(1), src(2)]);
    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
  });

  it('annuler rétablit l’ordre enregistré', async () => {
    shop(photos(2));
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Descendre la photo 1'));
    await user.click(button('Annuler l’ordre'));
    expect(sources()).toEqual([src(1), src(2)]);
    expect(noButton('Enregistrer l’ordre')).not.toBeInTheDocument();
  });

  it('coupure réseau : l’ordre choisi est gardé et peut être renvoyé', async () => {
    shop(photos(2));
    server.use(http.put(`${PHOTOS}order/`, () => HttpResponse.error()));
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Descendre la photo 1'));
    await user.click(button('Enregistrer l’ordre'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Pas de connexion/);
    expect(sources()).toEqual([src(2), src(1)]);
    expect(button('Enregistrer l’ordre')).toBeInTheDocument();
  });

  it('invalid_order : la liste est relue', async () => {
    const api = shop(photos(2));
    server.use(
      http.put(`${PHOTOS}order/`, () => {
        api.set(photos(3));
        return fail('invalid_order', 400);
      }),
    );
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Descendre la photo 1'));
    await user.click(button('Enregistrer l’ordre'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/La liste a changé/);
    expect(await screen.findByText('3 photos sur 10')).toBeInTheDocument();
  });
});

describe('retrait', () => {
  const dialog = () => screen.getByRole('alertdialog');
  const confirm = () => within(dialog()).getByRole('button', { name: 'Retirer' });

  it('demande confirmation, retire, annonce et rend le focus au titre', async () => {
    const api = shop(photos(2));
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Retirer la photo 2'));
    expect(dialog()).toHaveAccessibleName('Retirer cette photo ?');
    await user.click(confirm());
    expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
    expect(screen.getByText('Photo retirée.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus());
    expect(api.calls).toEqual([['DELETE 2']]);
  });

  it('« Annuler » garde la photo et rend le focus à son bouton', async () => {
    shop(photos(2));
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Retirer la photo 1'));
    await user.click(within(dialog()).getByRole('button', { name: 'Annuler' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(button('Retirer la photo 1')).toHaveFocus();
    expect(items()).toHaveLength(2);
  });

  it('vitrine en ligne avec une seule photo : expliqué avant, le retrait est bloqué', async () => {
    shop(photos(1), 'active');
    await open();
    await screen.findByText('1 photo sur 10');
    const remove = button('Retirer la photo 1');
    expect(remove).toBeDisabled();
    expect(remove).toHaveAccessibleDescription(/ajoutez-en une autre avant de retirer celle-ci/);
  });

  it('remis en client, seule photo d’une vitrine en ligne : rien ne promet un ajout', async () => {
    server.use(role('client'));
    shop(photos(1), 'active');
    await open();
    await screen.findByText(/pas en ajouter/);
    expect(button('Retirer la photo 1')).toHaveAccessibleDescription(
      'C’est votre seule photo : une vitrine en ligne en garde au moins une. Elle ne peut pas être retirée.',
    );
  });

  it('422 shop_incomplete (mise en ligne entre-temps) : expliqué dans la fenêtre', async () => {
    shop(photos(1));
    server.use(http.delete(`${PHOTOS}1/`, () => fail('shop_incomplete', 422)));
    const { user } = await open();
    await screen.findByText('1 photo sur 10');
    await user.click(button('Retirer la photo 1'));
    await user.click(confirm());
    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(
      'Une vitrine en ligne garde au moins une photo',
    );
  });

  it('déjà retirée (404) : c’est le résultat voulu', async () => {
    const api = shop(photos(2));
    server.use(
      http.delete(`${PHOTOS}2/`, () => {
        api.set(photos(1));
        return fail('not_found', 404);
      }),
    );
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Retirer la photo 2'));
    await user.click(confirm());
    expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });
});

const online = () => act(async () => void window.dispatchEvent(new Event('online')));
const picker = () => screen.queryByLabelText('Choisir une photo');
const unsure = (text: RegExp) => screen.findByText(text, undefined, slow);

describe('réponse et relecture perdues', () => {
  /** La photo est rattachée, mais ni la réponse ni la relecture n'arrivent. */
  async function lostAdd(taken = true) {
    const state = shop([]);
    server.use(
      http.post(PHOTOS, async ({ request }) => {
        const body = (await request.json()) as { media_id: string };
        state.calls.push(['POST', body]);
        if (taken) state.attach(body.media_id);
        state.link.down = true;
        return HttpResponse.error();
      }),
    );
    const view = await open();
    await upload(view.user);
    await unsure(/nous ne savons pas si la photo a été ajoutée/);
    return { state, ...view };
  }

  it('ajout : ni « aucune photo », ni second envoi possible', async () => {
    const { state, container } = await lostAdd();
    expect(screen.queryByText(/Aucune photo/)).not.toBeInTheDocument();
    // Caché : la recherche par rôle ne le voit plus.
    expect(screen.queryByRole('button', { name: 'Changer de photo' })).not.toBeInTheDocument();
    expect(noButton('Réessayer l’ajout')).not.toBeInTheDocument();
    const reads = state.link.reads;
    await act(() => delay(200));
    expect(state.link.reads).toBe(reads);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('ajout : le réseau revenu, la photo est là, une seule fois', async () => {
    const { state } = await lostAdd();
    state.link.down = false;
    await online();
    expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
    expect(screen.getByText('Photo ajoutée à votre vitrine.')).toBeInTheDocument();
    expect(picker()).toBeInTheDocument();
    expect(state.calls).toHaveLength(1);
  });

  it('ajout qui n’était pas passé : le même envoi est proposé de nouveau', async () => {
    const { state, user } = await lostAdd(false);
    state.link.down = false;
    await user.click(button('Vérifier'));
    expect(
      await screen.findByRole('button', { name: 'Réessayer l’ajout' }, slow),
    ).toBeInTheDocument();
  });

  async function lostRemoval() {
    const state = shop(photos(2));
    server.use(
      http.delete(`${PHOTOS}:id/`, () => {
        state.set([photo(2)]);
        state.link.down = true;
        return HttpResponse.error();
      }),
    );
    const view = await open();
    await screen.findByText('2 photos sur 10');
    await view.user.click(button('Retirer la photo 1'));
    await view.user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Retirer' }),
    );
    await unsure(/nous ne savons pas si la photo a été retirée/);
    return { state, ...view };
  }

  it('retrait : fenêtre fermée, rien à retirer ni à ordonner tant que ce n’est pas vérifié', async () => {
    const { state } = await lostRemoval();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.queryByText('2 photos sur 10')).not.toBeInTheDocument();
    expect(button('Retirer la photo 1')).toBeDisabled();
    expect(button('Descendre la photo 1')).toBeDisabled();
    // Le champ reste monté, caché et désactivé : l'envoi en cours n'est pas perdu.
    expect(picker()).not.toBeVisible();
    expect(picker()).toBeDisabled();
    state.link.down = false;
    await online();
    expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
    expect(sources()).toEqual([src(2)]);
  });

  it('retrait sans réponse mais relecture possible : la photo disparaît, sans erreur', async () => {
    const state = shop(photos(2));
    server.use(
      http.delete(`${PHOTOS}:id/`, () => {
        state.set([photo(2)]);
        return HttpResponse.error();
      }),
    );
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await user.click(button('Retirer la photo 1'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Retirer' }),
    );
    expect(await screen.findByText('Photo retirée.', undefined, slow)).toBeInTheDocument();
    expect(items()).toHaveLength(1);
  });

  async function reorderLost(down: boolean) {
    const state = shop(photos(2));
    server.use(
      http.put(`${PHOTOS}order/`, () => {
        state.set([photo(2), photo(1)]);
        state.link.down = down;
        return HttpResponse.error();
      }),
    );
    const view = await open();
    await screen.findByText('2 photos sur 10');
    await view.user.click(button('Descendre la photo 1'));
    await view.user.click(button('Enregistrer l’ordre'));
    return { state, ...view };
  }

  it('ordre : « Annuler » n’est pas proposé ; le réseau revenu, l’ordre du serveur', async () => {
    const { state } = await reorderLost(true);
    await unsure(/nous ne savons pas si le nouvel ordre a été enregistré/);
    expect(noButton('Annuler l’ordre')).not.toBeInTheDocument();
    state.link.down = false;
    await online();
    await waitFor(() => expect(sources()).toEqual([src(2), src(1)]), slow);
    expect(noButton('Annuler l’ordre')).not.toBeInTheDocument();
  });

  it('ordre sans réponse mais relecture possible : dit enregistré', async () => {
    await reorderLost(false);
    expect(await screen.findByText('Ordre enregistré.', undefined, slow)).toBeInTheDocument();
    expect(sources()).toEqual([src(2), src(1)]);
  });
});

describe('ajout', () => {
  it('une photo déjà dans la liste n’y entre pas deux fois', async () => {
    shop(photos(2));
    server.use(http.post(PHOTOS, () => HttpResponse.json(photo(1), { status: 200 })));
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await upload(user);
    expect(
      await screen.findByText('Photo ajoutée à votre vitrine.', undefined, slow),
    ).toBeInTheDocument();
    expect(items()).toHaveLength(2);
  });

  it('un nouvel envoi efface l’alerte de la photo refusée', async () => {
    shop([]);
    server.use(http.post(PHOTOS, () => fail('media_failed', 422)));
    const { user } = await open();
    await upload(user);
    const alert = /n’a pas pu être utilisée/;
    expect(await screen.findByText(alert, undefined, slow)).toBeInTheDocument();
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.post(`${API}/api/v1/media/upload-url/`, async () => {
        await held;
        return fail('server_error', 500);
      }),
    );
    await upload(user);
    await waitFor(() => expect(screen.queryByText(alert)).not.toBeInTheDocument());
    release();
  });
});

describe('doute levé : le résultat est dit, le focus ne tombe pas', () => {
  const title = () => screen.getByRole('heading', { level: 1 });

  async function doubted(
    write: (state: ReturnType<typeof shop>) => void,
    act_: (user: ReturnType<typeof userEvent.setup>) => Promise<void>,
    method: 'delete' | 'put' | 'post',
  ) {
    const state = shop(photos(2));
    const path =
      method === 'delete' ? `${PHOTOS}:id/` : method === 'put' ? `${PHOTOS}order/` : PHOTOS;
    server.use(
      http[method](path, () => {
        write(state);
        state.link.down = true;
        return HttpResponse.error();
      }),
    );
    const { user } = await open();
    await screen.findByText('2 photos sur 10');
    await act_(user);
    await screen.findByRole('button', { name: 'Vérifier' }, slow);
    state.link.down = false;
    await user.click(button('Vérifier'));
  }
  const remove = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.click(button('Retirer la photo 1'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Retirer' }),
    );
  };
  const reorder = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.click(button('Descendre la photo 1'));
    await user.click(button('Enregistrer l’ordre'));
  };

  it.each([
    ['retrait passé', 'delete', remove, [photo(2)], 'Photo retirée.'],
    [
      'retrait pas encore vu',
      'delete',
      remove,
      null,
      /est encore là pour l’instant.*peut encore aboutir : revenez sur cette page plus tard/,
    ],
    ['ordre passé', 'put', reorder, [photo(2), photo(1)], 'Ordre enregistré.'],
    ['ordre pas encore vu', 'put', reorder, null, /nouvel ordre n’apparaît pas pour l’instant/],
    ['ajout pas encore vu', 'post', upload, null, /photo n’apparaît pas pour l’instant/],
  ] as const)('%s', async (_, method, gesture, after, said) => {
    await doubted((state) => after && state.set([...after]), gesture, method);
    expect(await screen.findByText(said, undefined, slow)).toBeInTheDocument();
    await waitFor(() => expect(title()).toHaveFocus());
  });
});
