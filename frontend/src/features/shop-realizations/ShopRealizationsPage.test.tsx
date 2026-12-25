/** Gérer ses réalisations : ajouter, légender, ordonner, retirer (FE-022). */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import { allMediaHandlers, MEDIA_ID } from '../media/mediaMocks';

const LIST = `${API}/api/v1/shops/7/realizations/`;
interface Work {
  id: number;
  caption: string;
  position: number;
  images: object;
}
const work = (id: number, caption = ''): Work => ({
  id,
  caption,
  position: id - 1,
  images: Object.fromEntries(
    [200, 600].map((width) => [
      width,
      { url: `https://media.example/${id}/${width}.webp`, width, height: width },
    ]),
  ),
});

/** Galerie simulée ; `calls` retient ce qui a été écrit. */
function gallery(initial: Work[]) {
  let items = initial;
  const calls: [string, unknown?][] = [];
  server.use(
    http.get(LIST, () => HttpResponse.json({ next: null, previous: null, results: items })),
    http.post(LIST, async ({ request }) => {
      const body = (await request.json()) as { caption: string };
      calls.push(['POST', body]);
      const added = work(99, body.caption.replace('622 12 34 56', '[PHONE]'));
      items = [...items.filter(({ id }) => id !== 99), added];
      return HttpResponse.json(added, { status: 201 });
    }),
    http.patch(`${LIST}:id/`, async ({ request, params }) => {
      const body = (await request.json()) as { caption: string };
      calls.push([`PATCH ${String(params.id)}`, body]);
      const changed = work(Number(params.id), body.caption.replace('622 12 34 56', '[PHONE]'));
      items = items.map((item) => (item.id === changed.id ? changed : item));
      return HttpResponse.json(changed);
    }),
    http.put(`${LIST}order/`, async ({ request }) => {
      const { ids } = (await request.json()) as { ids: number[] };
      calls.push(['PUT', ids]);
      items = ids.map((id) => items.find((item) => item.id === id)!);
      return HttpResponse.json({ results: items });
    }),
    http.delete(`${LIST}:id/`, ({ params }) => {
      calls.push([`DELETE ${String(params.id)}`]);
      items = items.filter(({ id }) => id !== Number(params.id));
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { calls, set: (next: Work[]) => (items = next) };
}

const mine = (status = 'active') =>
  http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json({ ...exampleShop, status }));

beforeEach(() =>
  server.use(
    ...referentialHandlers,
    ...allMediaHandlers(),
    mine(),
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
  ),
);
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

const THREE = [work(1, 'Robe'), work(2, 'Boubou'), work(3)];
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const noButton = (name: string | RegExp) => screen.queryByRole('button', { name });
const items = () =>
  within(screen.getByRole('list', { name: 'Vos réalisations' })).getAllByRole('listitem');
const captions = () => items().map((item) => item.querySelector('p')?.textContent);

async function open(route = '/vitrine/realisations') {
  const view = renderApp(route, { withSession: true });
  await screen.findByRole('heading', { level: 1, name: 'Mes réalisations' });
  return { ...view, user: userEvent.setup({ applyAccept: false }) };
}
async function openList(works = THREE) {
  const api = gallery(works);
  const view = await open();
  await screen.findByRole('list', { name: 'Vos réalisations' });
  return { ...api, ...view };
}
const photo = () => new File([new Uint8Array(2000)], 'p.jpg', { type: 'image/jpeg' });
async function upload(user: ReturnType<typeof userEvent.setup>) {
  await user.upload(await screen.findByLabelText('Choisir une photo'), photo());
  return screen.findByLabelText('Légende', {}, { timeout: 5000 });
}
const fail = (code: string, status: number, details = {}) =>
  HttpResponse.json(apiError(code, 'x', details), { status });

describe('la page', () => {
  it('s’ouvre depuis « Ma vitrine » et montre la galerie, sans violation axe', async () => {
    gallery(THREE);
    const user = userEvent.setup();
    const { container } = renderApp('/vitrine', { withSession: true });
    await user.click(await screen.findByRole('link', { name: 'Gérer mes réalisations' }));
    await screen.findByRole('heading', { level: 1, name: 'Mes réalisations' });
    await waitFor(() => expect(captions()).toEqual(['Robe', 'Boubou', 'Sans légende']));
    expect(screen.getByText('3 réalisations sur 30')).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('galerie vide : invite à ajouter une première photo', async () => {
    gallery([]);
    await open();
    expect(await screen.findByText(/Ajoutez une première photo/)).toBeInTheDocument();
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
  });

  it('30 réalisations : le message de limite remplace l’envoi', async () => {
    await openList(Array.from({ length: 30 }, (_, i) => work(i + 1)));
    expect(screen.getByText(/Vous avez 30 réalisations, le maximum/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
  });

  it('sans vitrine : invite à la créer', async () => {
    server.use(http.get(`${API}/api/v1/shops/mine/`, () => fail('not_found', 404)));
    renderApp('/vitrine/realisations', { withSession: true });
    expect(await screen.findByRole('link', { name: 'Créer ma vitrine' })).toBeInTheDocument();
  });

  it('vitrine fermée : le retrait reste, sans ajout, légende ni ordre', async () => {
    server.use(mine('closed'));
    await openList();
    expect(screen.getByText(/Votre vitrine est fermée/)).toBeInTheDocument();
    expect(button('Retirer la réalisation 1')).toBeInTheDocument();
    expect(noButton(/Modifier la légende|Monter|Descendre/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
  });

  it('galerie illisible : message, puis « Réessayer »', async () => {
    let n = 0;
    server.use(
      http.get(LIST, () =>
        ++n === 1
          ? fail('forbidden', 403)
          : HttpResponse.json({ next: null, previous: null, results: THREE }),
      ),
    );
    const { user } = await open();
    await user.click(await screen.findByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(items()).toHaveLength(3));
  });

  it('hors ligne sans données : dit qu’il faut le réseau', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.error()));
    renderApp('/vitrine/realisations', { withSession: true });
    act(() => void window.dispatchEvent(new Event('offline')));
    expect(
      await screen.findByText('Hors ligne. Cet écran a besoin du réseau.'),
    ).toBeInTheDocument();
  });
});

describe('ajouter', () => {
  it('photo, légende, ajout : la réalisation paraît telle que le serveur la garde', async () => {
    const { user, calls } = await openList();
    const caption = await upload(user);
    expect(caption).toHaveAccessibleDescription(/200 caractères au plus.*masqués/);
    await user.type(caption, ' Pagne, 622 12 34 56 ');
    await user.click(button('Ajouter à ma vitrine'));
    await waitFor(() => expect(items()).toHaveLength(4));
    expect(calls).toEqual([['POST', { media_id: MEDIA_ID, caption: 'Pagne, 622 12 34 56' }]]);
    expect(captions()[3]).toBe('Pagne, [PHONE]');
    const status = screen.getByText('Réalisation ajoutée.');
    expect(status).toHaveAttribute('role', 'status');
    expect(screen.getByText('4 réalisations sur 30')).toBeInTheDocument();
    // Prêt pour la photo suivante.
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
    expect(screen.queryByLabelText('Légende')).not.toBeInTheDocument();
  });

  it('coupure pendant l’ajout : la photo et la légende restent, et réessayer n’en crée qu’une', async () => {
    const { user, calls } = await openList();
    await user.type(await upload(user), 'Pagne');
    server.use(http.post(LIST, () => HttpResponse.error(), { once: true }));
    await user.click(button('Ajouter à ma vitrine'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Pas de connexion/);
    expect(screen.getByLabelText('Légende')).toHaveValue('Pagne');
    await user.click(button('Ajouter à ma vitrine'));
    await waitFor(() => expect(items()).toHaveLength(4));
    expect(calls).toHaveLength(1);
  });

  it('ajout déjà reçu avec une autre légende : la liste est relue et on le dit', async () => {
    const { user, set } = await openList();
    await user.type(await upload(user), 'Autre');
    server.use(
      http.post(LIST, () => {
        set([...THREE, work(99, 'Pagne')]);
        return fail('media_already_used', 409);
      }),
    );
    await user.click(button('Ajouter à ma vitrine'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/déjà dans vos réalisations/);
    await waitFor(() => expect(items()).toHaveLength(4));
    expect(screen.queryByLabelText('Légende')).not.toBeInTheDocument();
  });

  it('galerie remplie depuis un autre téléphone : message, liste relue', async () => {
    const { user, set } = await openList();
    await upload(user);
    server.use(
      http.post(LIST, () => {
        set(Array.from({ length: 30 }, (_, i) => work(i + 1)));
        return fail('realization_limit', 400, { max: 30 });
      }),
    );
    await user.click(button('Ajouter à ma vitrine'));
    await waitFor(() => expect(items()).toHaveLength(30));
    expect(screen.getByText(/Vous avez 30 réalisations, le maximum/)).toBeInTheDocument();
  });

  it('légende trop longue : dit de combien, rien n’est envoyé', async () => {
    const { user, calls } = await openList();
    const field = await upload(user);
    await user.click(field);
    await user.paste('🧵'.repeat(203));
    await user.click(button('Ajouter à ma vitrine'));
    expect(await screen.findByText('200 caractères au plus : retirez-en 3.')).toBeInTheDocument();
    expect(field).toHaveFocus();
    expect(calls).toEqual([]);
  });

  it('« Changer de photo » : l’ancienne ne peut plus être ajoutée', async () => {
    const { user } = await openList();
    await upload(user);
    await user.click(button('Changer de photo'));
    expect(noButton('Ajouter à ma vitrine')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
  });

  it('pendant l’ajout, la photo ne peut pas être changée', async () => {
    const { user } = await openList();
    await upload(user);
    let release = () => {};
    server.use(
      http.post(LIST, async () => {
        await new Promise<void>((resolve) => (release = resolve));
        return HttpResponse.json(work(99), { status: 201 });
      }),
    );
    await user.click(button('Ajouter à ma vitrine'));
    expect(button('Changer de photo')).toBeDisabled();
    await waitFor(() => {
      release();
      expect(items()).toHaveLength(4);
    });
  });

  it('une photo refusée ne reprend pas le focus pendant qu’on fait autre chose', async () => {
    const { user } = await openList();
    await user.upload(
      screen.getByLabelText('Choisir une photo'),
      new File(['x'], 'p.pdf', { type: 'application/pdf' }),
    );
    await waitFor(() => expect(screen.getByRole('alert')).toHaveFocus());
    await user.click(button('Monter la réalisation 3'));
    await act(() => delay(30));
    expect(button('Monter la réalisation 2')).toHaveFocus();
  });
});

describe('légende', () => {
  it('se corrige ; celle du serveur s’affiche, le focus revient au bouton', async () => {
    const { user, calls } = await openList();
    await user.click(button('Modifier la légende de la réalisation 2'));
    const field = screen.getByLabelText('Légende de la réalisation 2');
    expect(field).toHaveFocus();
    expect(field).toHaveValue('Boubou');
    await user.clear(field);
    await user.type(field, 'Boubou 622 12 34 56{Enter}');
    await waitFor(() => expect(captions()[1]).toBe('Boubou [PHONE]'));
    expect(calls).toEqual([['PATCH 2', { caption: 'Boubou 622 12 34 56' }]]);
    expect(button('Modifier la légende de la réalisation 2')).toHaveFocus();
  });

  it('« Annuler » ne change rien ; inchangée, rien n’est envoyé', async () => {
    const { user, calls } = await openList();
    await user.click(button('Modifier la légende de la réalisation 1'));
    await user.type(screen.getByLabelText('Légende de la réalisation 1'), ' rouge');
    await user.click(button('Annuler'));
    expect(captions()[0]).toBe('Robe');
    await user.click(button('Modifier la légende de la réalisation 1'));
    expect(screen.getByLabelText('Légende de la réalisation 1')).toHaveValue('Robe');
    await user.click(button('Enregistrer la légende'));
    expect(screen.queryByLabelText('Légende de la réalisation 1')).not.toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it('en échec : la saisie reste, avec le message', async () => {
    const { user } = await openList();
    server.use(http.patch(`${LIST}1/`, () => fail('server_error', 500)));
    await user.click(button('Modifier la légende de la réalisation 1'));
    await user.type(screen.getByLabelText('Légende de la réalisation 1'), ' rouge');
    await user.click(button('Enregistrer la légende'));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByLabelText('Légende de la réalisation 1')).toHaveValue('Robe rouge');
  });
});

describe('ordre', () => {
  it('plusieurs déplacements, un seul envoi ; annoncés, le focus suit la photo', async () => {
    const { user, calls } = await openList();
    expect(button('Monter la réalisation 1')).toBeDisabled();
    expect(button('Descendre la réalisation 3')).toBeDisabled();
    expect(noButton('Enregistrer l’ordre')).not.toBeInTheDocument();

    await user.click(button('Monter la réalisation 3'));
    expect(captions()).toEqual(['Robe', 'Sans légende', 'Boubou']);
    expect(screen.getByText('Déplacée en position 2 sur 3.')).toHaveAttribute('role', 'status');
    expect(button('Monter la réalisation 2')).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(captions()).toEqual(['Sans légende', 'Robe', 'Boubou']);
    // Tout en haut, « Monter » n'agit plus : le focus passe à « Descendre ».
    expect(button('Descendre la réalisation 1')).toHaveFocus();
    expect(calls).toEqual([]);

    await user.click(button('Enregistrer l’ordre'));
    expect(await screen.findByText('Ordre enregistré.')).toHaveAttribute('role', 'status');
    expect(calls).toEqual([['PUT', [3, 1, 2]]]);
    expect(noButton('Enregistrer l’ordre')).not.toBeInTheDocument();
    expect(captions()).toEqual(['Sans légende', 'Robe', 'Boubou']);
  });

  it('« Annuler l’ordre » rend l’ordre enregistré', async () => {
    const { user, calls } = await openList();
    await user.click(button('Descendre la réalisation 1'));
    await user.click(button('Annuler l’ordre'));
    expect(captions()).toEqual(['Robe', 'Boubou', 'Sans légende']);
    expect(noButton('Enregistrer l’ordre')).not.toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it('en échec : l’ordre choisi reste à enregistrer', async () => {
    const { user } = await openList();
    server.use(http.put(`${LIST}order/`, () => HttpResponse.error()));
    await user.click(button('Descendre la réalisation 1'));
    await user.click(button('Enregistrer l’ordre'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/Pas de connexion/);
    expect(captions()).toEqual(['Boubou', 'Robe', 'Sans légende']);
    expect(button('Enregistrer l’ordre')).toBeInTheDocument();
  });

  it('liste changée ailleurs : relue, on le dit, et le nouvel envoi est complet', async () => {
    const { user, calls, set } = await openList();
    await user.click(button('Descendre la réalisation 1'));
    server.use(
      http.put(
        `${LIST}order/`,
        () => {
          set([...THREE, work(4, 'Pagne')]);
          return fail('invalid_order', 400, { missing: [4], unknown: [], duplicates: [] });
        },
        { once: true },
      ),
    );
    await user.click(button('Enregistrer l’ordre'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/a changé/);
    await waitFor(() => expect(captions()).toEqual(['Boubou', 'Robe', 'Sans légende', 'Pagne']));
    await user.click(button('Enregistrer l’ordre'));
    await waitFor(() => expect(calls).toEqual([['PUT', [2, 1, 3, 4]]]));
  });
});

describe('retirer', () => {
  it('après confirmation ; un ordre pas encore enregistré reste', async () => {
    const { user, calls } = await openList();
    await user.click(button('Monter la réalisation 3'));
    await user.click(button('Retirer la réalisation 1'));
    const dialog = screen.getByRole('alertdialog', { name: 'Retirer cette réalisation ?' });
    await user.click(within(dialog).getByRole('button', { name: 'Retirer' }));
    await waitFor(() => expect(captions()).toEqual(['Sans légende', 'Boubou']));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByText('Réalisation retirée.')).toHaveAttribute('role', 'status');
    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
    await user.click(button('Enregistrer l’ordre'));
    await waitFor(() => expect(calls).toEqual([['DELETE 1'], ['PUT', [3, 2]]]));
  });

  it('« Annuler » ne retire rien', async () => {
    const { user, calls } = await openList();
    await user.click(button('Retirer la réalisation 1'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Annuler' }),
    );
    expect(items()).toHaveLength(3);
    expect(calls).toEqual([]);
  });

  it('en échec : le message est dans la fenêtre, la réalisation reste', async () => {
    const { user } = await openList();
    server.use(http.delete(`${LIST}1/`, () => HttpResponse.error()));
    await user.click(button('Retirer la réalisation 1'));
    const dialog = screen.getByRole('alertdialog');
    await user.click(within(dialog).getByRole('button', { name: 'Retirer' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/Pas de connexion/);
    expect(items()).toHaveLength(3);
  });

  it('déjà retirée ailleurs (404) : elle disparaît, sans erreur', async () => {
    const { user } = await openList();
    server.use(http.delete(`${LIST}1/`, () => fail('not_found', 404)));
    await user.click(button('Retirer la réalisation 1'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Retirer' }),
    );
    await waitFor(() => expect(captions()).toEqual(['Boubou', 'Sans légende']));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});

it('« Ma vitrine » et la page publique montrent le changement tout de suite', async () => {
  gallery(THREE);
  server.use(
    http.get(`${API}/api/v1/shops/7/`, () =>
      HttpResponse.json({ ...exampleShop, status: 'active' }),
    ),
  );
  const user = userEvent.setup();
  renderApp('/shops/7', { withSession: true });
  await screen.findByText('Robe');
  await user.click(screen.getAllByRole('link', { name: 'Vitrine' })[0]!);
  const link = await screen.findAllByRole('link', { name: /Ma vitrine|Gérer mes réalisations/ });
  if (!link[0]!.textContent?.includes('Gérer')) await user.click(link[0]!);
  await user.click(await screen.findByRole('link', { name: 'Gérer mes réalisations' }));
  await screen.findByRole('list', { name: 'Vos réalisations' });
  await user.click(button('Retirer la réalisation 1'));
  await user.click(
    within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Retirer' }),
  );
  await waitFor(() => expect(items()).toHaveLength(2));
  await user.click(screen.getByRole('link', { name: 'Retour à ma vitrine' }));
  await screen.findByText('Boubou');
  expect(screen.queryByText('Robe')).not.toBeInTheDocument();
  await user.click(screen.getByRole('link', { name: 'Vue publique' }));
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/shops/7'));
  await act(() => delay(100));
  await screen.findByText('Boubou');
  expect(screen.queryByText('Robe')).not.toBeInTheDocument();
});
