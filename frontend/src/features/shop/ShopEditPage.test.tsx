import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const activeShop = { ...exampleShop, status: 'active' };

function mockMine(shop: object | null) {
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/shops/mine/`, () =>
      shop
        ? HttpResponse.json(shop)
        : HttpResponse.json(apiError('not_found', 'Aucune vitrine.'), { status: 404 }),
    ),
  );
}

async function openForm(shop: object | null = exampleShop) {
  mockMine(shop);
  const view = renderApp('/vitrine/modifier', { withSession: true });
  if (shop) await screen.findByLabelText('Nom de la vitrine');
  return { ...view, user: userEvent.setup() };
}

const save = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole('button', { name: 'Enregistrer' }));

function capturePatch(response: () => Response = () => HttpResponse.json(exampleShop)) {
  const calls: unknown[] = [];
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async ({ request }) => {
      calls.push(await request.json());
      return response();
    }),
  );
  return calls;
}

describe('Modification de la vitrine', () => {
  it('préremplit le formulaire avec la vitrine, sans violation axe', async () => {
    const { container } = await openForm();
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier Mariama');
    expect(screen.getByLabelText('Description')).toHaveValue('Couture sur mesure et retouches.');
    expect(screen.getByRole('checkbox', { name: 'Couture et stylisme' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Coiffure' })).not.toBeChecked();
    expect(screen.getByLabelText('Commune')).toHaveValue('kaloum');
    expect(screen.getByLabelText('Quartier')).toHaveValue('kaloum-almamya');
    expect(screen.getByLabelText('Latitude')).toHaveValue('9.5092');
    expect(screen.getByLabelText('Longitude')).toHaveValue('-13.7122');
    expect(screen.getByLabelText('Lundi, plage 1, ouverture')).toHaveValue('08:00');
    expect(screen.getByLabelText('Lundi, plage 1, fermeture')).toHaveValue('18:00');
    expect(screen.getByLabelText('Téléphone')).toHaveValue('622 12 34 56');
    expect(screen.getByLabelText('WhatsApp')).toHaveValue('622 12 34 56');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('description : texte sur plusieurs lignes envoyé seul, puis montré tel que le serveur le garde', async () => {
    const calls = capturePatch(() =>
      HttpResponse.json({ ...exampleShop, description: 'Robes\nAppelez [PHONE]' }),
    );
    const { user } = await openForm();
    const field = screen.getByLabelText('Description');
    expect(field).toHaveAccessibleDescription(
      '500 caractères au plus. Les numéros de téléphone y sont masqués : indiquez-les dans « Vous joindre ».',
    );
    await user.clear(field);
    await user.type(field, ' Robes{Enter}Appelez 622 12 34 56 ');
    await save(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(calls).toEqual([{ description: 'Robes\nAppelez 622 12 34 56' }]);
    expect(screen.getByText(/Appelez \[PHONE\]/)).toBeInTheDocument();
  });

  it('description vidée : une chaîne vide, que l’API accepte (`null` serait refusé)', async () => {
    const calls = capturePatch();
    const { user } = await openForm();
    await user.clear(screen.getByLabelText('Description'));
    await save(user);
    await waitFor(() => expect(calls).toEqual([{ description: '' }]));
  });

  it('description trop longue : le texte reste, l’erreur dit de combien, rien n’est envoyé', async () => {
    const calls = capturePatch();
    const { user } = await openForm();
    const field = screen.getByLabelText('Description');
    await user.clear(field);
    await user.click(field);
    await user.paste('é'.repeat(503));
    await save(user);
    expect(await screen.findByText('500 caractères au plus : retirez-en 3.')).toBeInTheDocument();
    expect(field).toHaveFocus();
    expect(field).toHaveAttribute('aria-invalid', 'true');
    expect(field).toHaveValue('é'.repeat(503));
    expect(calls).toEqual([]);
  });

  it('description : un émoji compte pour un caractère, comme sur le serveur', async () => {
    const calls = capturePatch();
    const { user } = await openForm();
    const field = screen.getByLabelText('Description');
    await user.clear(field);
    await user.click(field);
    await user.paste('🧵'.repeat(500));
    await save(user);
    await waitFor(() => expect(calls).toHaveLength(1));
  });

  it('description refusée par le serveur : l’erreur est sous le champ', async () => {
    capturePatch(() =>
      HttpResponse.json(
        {
          ...apiError('validation_error', 'Données invalides.'),
          details: { description: ['Caractères non autorisés.'] },
        },
        { status: 400 },
      ),
    );
    const { user } = await openForm();
    const field = screen.getByLabelText('Description');
    await user.type(field, ' Neuf');
    await save(user);
    expect(await screen.findByText('Caractères non autorisés.')).toBeInTheDocument();
    expect(field).toHaveFocus();
  });

  it('envoie seulement les champs modifiés, puis affiche la vitrine avec une confirmation', async () => {
    const calls = capturePatch(() => HttpResponse.json({ ...exampleShop, name: 'Atelier Neuf' }));
    const { user } = await openForm();
    const name = screen.getByLabelText('Nom de la vitrine');
    await user.clear(name);
    await user.type(name, 'Atelier Neuf');
    await save(user);
    expect(await screen.findByRole('heading', { name: 'Atelier Neuf' })).toBeInTheDocument();
    expect(calls).toEqual([{ name: 'Atelier Neuf' }]);
    expect(await screen.findByText(/^Vos modifications sont enregistrées/)).toHaveAttribute(
      'role',
      'status',
    );
  });

  it("n'envoie pas de requête quand rien n'a changé", async () => {
    const calls = capturePatch();
    const { user } = await openForm();
    await save(user);
    expect(await screen.findByRole('status')).toHaveTextContent('Aucune modification');
    expect(calls).toEqual([]);
  });

  it('envoie null pour un champ vidé, et les nouveaux horaires', async () => {
    const calls = capturePatch();
    const { user } = await openForm();
    await user.clear(screen.getByLabelText('Téléphone'));
    await user.click(screen.getByRole('button', { name: 'Supprimer la plage 1 du lundi' }));
    await user.click(screen.getByRole('button', { name: 'Ajouter une plage le samedi' }));
    await user.type(screen.getByLabelText('Samedi, plage 1, ouverture'), '09:00');
    await user.type(screen.getByLabelText('Samedi, plage 1, fermeture'), '13:00');
    await save(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(calls).toEqual([{ phone: null, opening_hours: { sat: [['09:00', '13:00']] } }]);
  });

  it('change de quartier en changeant de commune', async () => {
    const calls = capturePatch();
    const { user } = await openForm();
    await user.selectOptions(screen.getByLabelText('Commune'), 'matam');
    await user.selectOptions(screen.getByLabelText('Quartier'), 'matam-hamdallaye');
    await save(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(calls).toEqual([{ quartier: 'matam-hamdallaye' }]);
  });

  it('affiche les éléments manquants quand une vitrine active deviendrait incomplète (422)', async () => {
    capturePatch(() =>
      HttpResponse.json(
        apiError('shop_incomplete', 'Incomplète.', { missing: ['name', 'trades', 'quartier'] }),
        { status: 422 },
      ),
    );
    const { user } = await openForm(activeShop);
    await user.clear(screen.getByLabelText('Nom de la vitrine'));
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'X');
    await save(user);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Une vitrine en ligne doit garder');
    expect(alert).toHaveTextContent('le nom, les métiers, le quartier');
    await waitFor(() => expect(alert).toHaveFocus());
  });

  it('explique qu’une vitrine fermée ne se modifie plus (409)', async () => {
    capturePatch(() =>
      HttpResponse.json(apiError('invalid_transition', 'Fermée.'), { status: 409 }),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'X');
    await save(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Cette vitrine est fermée et ne peut plus être modifiée.',
    );
  });

  it('ne propose pas le formulaire pour une vitrine fermée', async () => {
    mockMine({ ...exampleShop, status: 'closed' });
    renderApp('/vitrine/modifier', { withSession: true });
    expect(await screen.findByRole('alert')).toHaveTextContent('fermée');
    expect(screen.queryByLabelText('Nom de la vitrine')).not.toBeInTheDocument();
  });

  it('invite à créer une vitrine quand il y en a pas', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
    );
    await openForm(null);
    expect(await screen.findByRole('link', { name: 'Créer ma vitrine' })).toBeInTheDocument();
  });

  it('affiche les erreurs 400 sous les champs', async () => {
    capturePatch(() =>
      HttpResponse.json(
        apiError('validation_error', 'Invalide.', { whatsapp: ['Numéro WhatsApp invalide.'] }),
        { status: 400 },
      ),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('WhatsApp'), '1');
    await save(user);
    await waitFor(() =>
      expect(screen.getByLabelText('WhatsApp')).toHaveAccessibleDescription(
        'Indicatif +224 Numéro WhatsApp invalide.',
      ),
    );
    await waitFor(() => expect(screen.getByLabelText('WhatsApp')).toHaveFocus());
  });

  it("refuse la modification d'une autre vitrine (403 not_owner)", async () => {
    capturePatch(() => HttpResponse.json(apiError('not_owner', 'Pas à vous.'), { status: 403 }));
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'X');
    await save(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('propriétaire');
  });
});

it.each([
  ['enregistrement', () => HttpResponse.json(exampleShop)],
  ['vitrine inchangée côté serveur', () => HttpResponse.json(activeShop)],
])('page quittée avant la réponse (%s) : l’adresse ne change pas', async (_name, answer) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let answered = false;
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async () => {
      await held;
      answered = true;
      return answer();
    }),
  );
  const { user } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), ' Neuf');
  await save(user);
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  release();
  await waitFor(() => expect(answered).toBe(true));
  await act(() => delay(50));
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
});

it('page quittée puis retrouvée avant la réponse : la vitrine enregistrée s’affiche', async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async () => {
      await held;
      server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)));
      return HttpResponse.json(exampleShop, { status: 200 });
    }),
  );
  const { user, back } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), ' Neuf');
  await save(user);
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  await back();
  await screen.findByLabelText('Nom de la vitrine');
  release();
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
});

/** Premier enregistrement retenu, page quittée puis retrouvée, avant la réponse. */
async function returnBeforeAnswer() {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const calls: unknown[] = [];
  const saved = { ...exampleShop, name: 'Atelier Neuf' };
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async ({ request }) => {
      calls.push(await request.json());
      if (calls.length === 1) await held;
      return HttpResponse.json(saved);
    }),
  );
  const view = await openForm();
  const name = screen.getByLabelText('Nom de la vitrine');
  await view.user.clear(name);
  await view.user.type(name, 'Atelier Neuf');
  await save(view.user);
  await view.user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  await view.back();
  await screen.findByLabelText('Nom de la vitrine');
  const answer = async () => {
    release();
    await act(() => delay(100));
  };
  return { ...view, calls, answer };
}

it('page retrouvée et saisie reprise avant la réponse : la nouvelle saisie reste, et part seule', async () => {
  const { user, calls, answer } = await returnBeforeAnswer();
  const description = screen.getByLabelText('Description');
  await user.clear(description);
  await user.type(description, 'Robes');
  await answer();
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine\/modifier$/);
  expect(screen.getByLabelText('Description')).toHaveValue('Robes');

  await save(user);
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  // Le nom affiché date d'avant le premier enregistrement : il ne doit pas l'annuler.
  expect(calls).toEqual([{ name: 'Atelier Neuf' }, { description: 'Robes' }]);
});

it('saisie reprise sans quitter la page : elle reste, avec ce qui est enregistré ou non', async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const calls: unknown[] = [];
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async ({ request }) => {
      calls.push(await request.json());
      if (calls.length === 1) await held;
      return HttpResponse.json(exampleShop);
    }),
  );
  const { user } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), ' Neuf');
  await save(user);
  await user.type(screen.getByLabelText('Description'), ' Robes');
  release();
  expect(
    await screen.findByText('Enregistré, sauf ce que vous avez saisi depuis.'),
  ).toHaveAttribute('role', 'status');
  await save(user);
  await waitFor(() => expect(calls).toHaveLength(2));
  expect(calls[1]).toEqual({ description: 'Couture sur mesure et retouches. Robes' });
});

it('nouvel envoi avant la réponse du premier : le premier ne redirige pas, l’échec du second se voit', async () => {
  const { user, calls, answer } = await returnBeforeAnswer();
  await user.type(screen.getByLabelText('Description'), ' Robes');
  await save(user);
  // Les envois se suivent : la vitrine garde toujours la dernière saisie.
  await act(() => delay(50));
  expect(calls).toEqual([{ name: 'Atelier Neuf' }]);
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let refused = 0;
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async () => {
      refused++;
      await held;
      return HttpResponse.json(apiError('server_error', 'x'), { status: 500 });
    }),
  );
  await answer();
  expect(refused).toBe(1);
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine\/modifier$/);
  release();
  expect(await screen.findByRole('alert')).toBeInTheDocument();
  expect(screen.getByLabelText('Description')).toHaveValue(
    'Couture sur mesure et retouches. Robes',
  );

  const retried = capturePatch();
  await save(user);
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  expect(retried).toEqual([{ description: 'Couture sur mesure et retouches. Robes' }]);
});
