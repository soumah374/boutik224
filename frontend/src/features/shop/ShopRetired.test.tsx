/** Métier, quartier ou commune désactivés que la vitrine détient encore (BE-062-a). */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import { exampleShop, exampleTrades, referentialHandlers } from '../../test/shopMocks';

const broderie = { code: 'broderie', name: 'Broderie', is_active: false };
const couture = { code: 'couture', name: 'Couture et stylisme', is_active: true };
const retired = {
  ...exampleShop,
  trades: ['couture', 'broderie'],
  trade_details: [couture, broderie],
};
const BRODERIE = 'Broderie (désactivé)';

type User = ReturnType<typeof userEvent.setup>;

async function openForm(shop: object = retired, trades: object[] = exampleTrades) {
  server.use(
    http.get(`${API}/api/v1/ref/trades/`, () => HttpResponse.json(trades)),
    ...referentialHandlers,
    http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(shop)),
  );
  const view = renderApp('/vitrine/modifier', { withSession: true });
  await screen.findByLabelText('Nom de la vitrine');
  return { ...view, user: userEvent.setup() };
}

function capturePatch(answer: (n: number) => Promise<Response> | Response) {
  const calls: unknown[] = [];
  server.use(
    http.patch(`${API}/api/v1/shops/7/`, async ({ request }) => {
      calls.push(await request.json());
      return answer(calls.length);
    }),
  );
  return calls;
}

/** Réponse retenue jusqu'à `release()` : la saisie reprise la devance à coup sûr. */
function heldPatch(body: object) {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  const calls = capturePatch(async () => {
    await gate;
    return HttpResponse.json(body);
  });
  return { calls, release: () => release() };
}

const box = (name: string) => screen.getByRole('checkbox', { name });
const save = (user: User) => user.click(screen.getByRole('button', { name: 'Enregistrer' }));
const options = (label: string) =>
  within(screen.getByLabelText(label))
    .getAllByRole('option')
    .map((option) => option.textContent)
    .slice(1);

describe('métier désactivé détenu', () => {
  it('est montré coché et signalé en toutes lettres, avec la règle, sans violation axe', async () => {
    const { container } = await openForm();
    expect(box(BRODERIE)).toBeChecked();
    expect(box(BRODERIE)).toHaveAccessibleDescription(
      'Désactivé : une fois retiré et enregistré, il ne peut plus être repris.',
    );
    expect(box('Couture et stylisme')).not.toHaveAccessibleDescription();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('sans métier désactivé : ni mention ni règle', async () => {
    await openForm(exampleShop);
    expect(screen.queryByText(/désactivé/i)).not.toBeInTheDocument();
    expect(box('Couture et stylisme')).toBeChecked();
    expect(screen.queryByRole('checkbox', { name: /Broderie/ })).not.toBeInTheDocument();
  });

  it('signalé même si le référentiel gardé une heure le liste encore', async () => {
    await openForm(retired, [...exampleTrades, { code: 'broderie', name: 'Broderie' }]);
    expect(screen.getAllByRole('checkbox', { name: /Broderie/ })).toEqual([box(BRODERIE)]);
  });

  it('compte dans les 5, et le retirer libère une place', async () => {
    const full = ['coiffure', 'menuiserie', 'maconnerie', 'couture', 'broderie'];
    const { user } = await openForm({ ...retired, trades: full });
    expect(box('Soudure')).toBeDisabled();
    await user.click(box(BRODERIE));
    expect(box('Soudure')).toBeEnabled();
  });

  it('retiré puis recoché avant d’enregistrer : rien ne part', async () => {
    const calls = capturePatch(() => HttpResponse.json(retired));
    const { user } = await openForm();
    await user.click(box(BRODERIE));
    expect(box(BRODERIE)).not.toBeChecked();
    await user.click(box(BRODERIE));
    await save(user);
    expect(await screen.findByRole('status')).toHaveTextContent('Aucune modification');
    expect(calls).toEqual([]);
  });

  it('gardé avec un métier en plus : renvoyé, sans jamais `trade_details`', async () => {
    const calls = capturePatch(() => HttpResponse.json(retired));
    const { user } = await openForm();
    await user.click(box('Coiffure'));
    await save(user);
    await waitFor(() => expect(calls).toEqual([{ trades: ['couture', 'broderie', 'coiffure'] }]));
  });

  it.each([
    ['référentiel à jour', exampleTrades],
    ['référentiel en retard', [...exampleTrades, { code: 'broderie', name: 'Broderie' }]],
  ])('retiré et enregistré : n’est plus proposé, même resté sur la page (%s)', async (_, ref) => {
    const without = { ...exampleShop, trades: ['couture'], trade_details: [couture] };
    const { calls, release } = heldPatch(without);
    const { user } = await openForm(retired, ref);
    await user.click(box(BRODERIE));
    await save(user);
    // Saisie reprise pendant l'envoi : la page reste.
    await user.type(screen.getByLabelText('Nom de la vitrine'), ' Neuf');
    release();
    await screen.findByText('Enregistré, sauf ce que vous avez saisi depuis.');
    expect(screen.queryByRole('checkbox', { name: /Broderie/ })).not.toBeInTheDocument();
    expect(calls).toEqual([{ trades: ['couture'] }]);
  });

  it('recoché pendant l’envoi : reste montré avec son nom tant que la case est cochée', async () => {
    const without = { ...exampleShop, trades: ['couture'], trade_details: [couture] };
    const { release } = heldPatch(without);
    const { user } = await openForm();
    await user.click(box(BRODERIE));
    await save(user);
    await user.click(box(BRODERIE));
    release();
    await screen.findByText('Enregistré, sauf ce que vous avez saisi depuis.');
    expect(box(BRODERIE)).toBeChecked();
  });

  it('échec d’envoi : le métier retiré reste recochable', async () => {
    capturePatch(() => HttpResponse.json(apiError('server_error', 'x'), { status: 500 }));
    const { user } = await openForm();
    await user.click(box(BRODERIE));
    await save(user);
    await screen.findByRole('alert');
    expect(box(BRODERIE)).not.toBeChecked();
  });

  it('API sans `trade_details` : le métier détenu reste décochable, sans mention', async () => {
    const older: Partial<typeof retired> = { ...retired };
    delete older.trade_details;
    await openForm(older);
    expect(box('broderie')).toBeChecked();
    expect(screen.queryByText(/désactivé/i)).not.toBeInTheDocument();
  });
});

describe('quartier et commune désactivés détenus', () => {
  const quartier = {
    ...exampleShop,
    quartier: { code: 'kaloum-ancien', name: 'Ancien marché' },
  };
  const commune = {
    ...exampleShop,
    commune: { code: 'dixinn', name: 'Dixinn' },
    quartier: { code: 'dixinn-port', name: 'Port' },
  };

  it('quartier : montré, choisi, signalé, et reproposé après un détour', async () => {
    const calls = capturePatch(() => HttpResponse.json(quartier));
    const { user } = await openForm(quartier);
    const field = screen.getByLabelText('Quartier');
    expect(field).toHaveValue('kaloum-ancien');
    expect(field).toHaveDisplayValue('Ancien marché (désactivé)');
    expect(field).toHaveAccessibleDescription(
      'Désactivé : une fois remplacé et enregistré, il ne peut plus être repris.',
    );
    await user.selectOptions(screen.getByLabelText('Commune'), 'matam');
    expect(options('Quartier')).toEqual(['Hamdallaye']);
    await user.selectOptions(screen.getByLabelText('Commune'), 'kaloum');
    await user.selectOptions(field, 'kaloum-ancien');
    await save(user);
    expect(await screen.findByRole('status')).toHaveTextContent('Aucune modification');
    expect(calls).toEqual([]);
  });

  it('commune : montrée avec le seul quartier détenu, sans violation axe', async () => {
    const { container } = await openForm(commune);
    expect(screen.getByLabelText('Commune')).toHaveDisplayValue('Dixinn (désactivée)');
    expect(screen.getByLabelText('Quartier')).toHaveDisplayValue('Port (désactivé)');
    expect(options('Quartier')).toEqual(['Port (désactivé)']);
    expect(screen.getByLabelText('Commune')).toHaveAccessibleDescription(
      'Désactivé : une fois remplacé et enregistré, il ne peut plus être repris.',
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it('remplacé et enregistré : n’est plus proposé, même resté sur la page', async () => {
    const { release } = heldPatch(exampleShop);
    const { user } = await openForm(commune);
    await user.selectOptions(screen.getByLabelText('Commune'), 'kaloum');
    await user.selectOptions(screen.getByLabelText('Quartier'), 'kaloum-almamya');
    await save(user);
    await user.type(screen.getByLabelText('Nom de la vitrine'), ' Neuf');
    release();
    await screen.findByText('Enregistré, sauf ce que vous avez saisi depuis.');
    expect(options('Commune')).toEqual(['Kaloum', 'Matam']);
    expect(screen.queryByText(/désactivé/i)).not.toBeInTheDocument();
  });
});
