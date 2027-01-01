import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import '../../i18n';
import { asDraft, asValidated, VERSION } from '../../test/legal';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import { updateApp } from './updateApp';

vi.mock('./updateApp', () => ({ updateApp: vi.fn(() => Promise.resolve()) }));

const versions = (publicProfile: string | null) => ({
  published: false,
  terms_version: null,
  privacy_version: null,
  public_profile_version: publicProfile,
});

function backend(publicProfile: string | null, role = 'client') {
  const state = {
    online: publicProfile,
    reads: 0,
    failRead: false,
    hold: undefined as undefined | Promise<void>,
    sent: [] as Record<string, unknown>[],
    refuse: undefined as string | undefined,
  };
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })),
    http.get(`${API}/api/v1/legal/`, async () => {
      state.reads++;
      await state.hold;
      if (state.failRead) return new HttpResponse(null, { status: 404 });
      return HttpResponse.json(versions(state.online));
    }),
    http.post(`${API}/api/v1/shops/`, async ({ request }) => {
      state.sent.push((await request.json()) as Record<string, unknown>);
      const code = state.refuse;
      state.refuse = undefined;
      if (code) return HttpResponse.json(apiError(code, 'Refus.'), { status: 409 });
      return HttpResponse.json(exampleShop, { status: 201 });
    }),
  );
  return state;
}

type Backend = ReturnType<typeof backend>;

const BOX = /J’ai compris/;
const FIELD = 'public_profile_consent_version';

async function fill(api: ReturnType<typeof backend>) {
  const user = userEvent.setup();
  renderApp('/vitrine/nouvelle', { withSession: true });
  await user.type(await screen.findByLabelText('Nom de la vitrine'), 'Atelier Mariama');
  // La version n'est lue qu'à l'envoi : une lecture faite à l'arrivée serait périmée.
  expect(api.reads).toBe(0);
  await user.click(screen.getByRole('checkbox', { name: BOX }));
  return user;
}
const create = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole('button', { name: 'Créer ma vitrine' }));

beforeEach(() => {
  asValidated();
  vi.mocked(updateApp).mockClear();
});

const name = () => screen.getByLabelText('Nom de la vitrine');
const refused = async (text: string | RegExp) =>
  expect(await screen.findByRole('alert')).toHaveTextContent(text);

describe('accord sur les informations publiques', () => {
  it.each([
    ['la version en ligne est le texte montré', VERSION, VERSION],
    ['aucune version en ligne', null, undefined],
  ])('%s', async (_, online, expected) => {
    const api = backend(online);
    const user = await fill(api);
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]![FIELD]).toBe(expected);
    expect(api.reads).toBe(1);
  });

  it('lecture lente : on attend en le disant, puis la preuve part avec la vitrine', async () => {
    const api = backend(VERSION);
    let answer!: () => void;
    api.hold = new Promise((resolve) => (answer = resolve));
    const user = await fill(api);
    await create(user);
    expect(await screen.findByText(/Vérification du texte à accepter/)).toBeInTheDocument();
    expect(api.sent).toEqual([]);
    answer();
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]![FIELD]).toBe(VERSION);
  });

  it('lecture en échec : rien n’est créé, la saisie reste, on peut réessayer', async () => {
    const api = backend(VERSION);
    api.failRead = true;
    const user = await fill(api);
    await create(user);
    await refused(/Votre vitrine n’est pas créée/);
    expect(api.sent).toEqual([]);
    expect(name()).toHaveValue('Atelier Mariama');
    expect(screen.getByRole('checkbox', { name: BOX })).toBeChecked();
    api.failRead = false;
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]![FIELD]).toBe(VERSION);
  });

  it('hors ligne : rien n’est créé, et on le dit', async () => {
    const api = backend(VERSION);
    const user = await fill(api);
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    await create(user);
    await refused(/Hors ligne/);
    expect(api.sent).toEqual([]);
    vi.restoreAllMocks();
  });

  it('version absente de l’application : mise à jour demandée, jamais de vitrine', async () => {
    const api = backend('2027-03-01');
    const user = await fill(api);
    await create(user);
    await refused('Mettez l’application à jour');
    await create(user);
    await waitFor(() => expect(api.reads).toBe(2));
    await refused('Mettez l’application à jour');
    await user.click(screen.getByRole('button', { name: 'Mettre à jour' }));
    expect(updateApp).toHaveBeenCalledTimes(1);
    expect(api.sent).toEqual([]);
    expect(name()).toHaveValue('Atelier Mariama');
  });

  it.each([
    ['l’application est en avance sur le serveur', '2026-06-01', false],
    ['le texte est encore un projet ici', VERSION, true],
  ])('%s : pas de vitrine sans preuve', async (_, online, draft) => {
    if (draft) asDraft();
    const api = backend(online);
    const user = await fill(api);
    await create(user);
    await refused(draft ? 'Mettez l’application à jour' : 'en cours de mise à jour');
    expect(api.sent).toEqual([]);
  });

  it('texte changé : versions relues, case décochée, nouvel accord demandé', async () => {
    const api = backend(VERSION);
    api.refuse = 'legal_version_outdated';
    const user = await fill(api);
    await create(user);
    await refused(/Le texte .* a changé\./);
    expect(screen.getByRole('checkbox', { name: BOX })).not.toBeChecked();
    expect(name()).toHaveValue('Atelier Mariama');
    expect(api.sent).toHaveLength(1);
    await user.click(screen.getByRole('checkbox', { name: BOX }));
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(2));
    expect(api.sent[1]![FIELD]).toBe(VERSION);
  });

  it('409 puis nouveau texte absent : un second appui ne crée rien', async () => {
    const api = backend(VERSION);
    api.refuse = 'legal_version_outdated';
    const user = await fill(api);
    // La version change entre la lecture faite à l'envoi et la création.
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        api.sent.push((await request.json()) as Record<string, unknown>);
        api.online = '2027-03-01';
        return HttpResponse.json(apiError('legal_version_outdated', 'Refus.'), { status: 409 });
      }),
    );
    await create(user);
    await refused('Mettez l’application à jour');
    await user.click(screen.getByRole('checkbox', { name: BOX }));
    await create(user);
    await waitFor(() => expect(api.reads).toBe(3));
    await refused('Mettez l’application à jour');
    expect(api.sent).toHaveLength(1);
  });

  it('plus publié : message clair, la vitrine se crée au second appui', async () => {
    const api = backend(VERSION);
    api.refuse = 'legal_not_published';
    const user = await fill(api);
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        api.sent.push((await request.json()) as Record<string, unknown>);
        api.online = null;
        const first = api.sent.length === 1;
        return first
          ? HttpResponse.json(apiError('legal_not_published', 'Refus.'), { status: 409 })
          : HttpResponse.json(exampleShop, { status: 201 });
      }),
    );
    await create(user);
    await refused('n’est plus demandé');
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(2));
    expect(api.sent[1]).not.toHaveProperty(FIELD);
  });
});

// N1 : l'équipe peut donner le rôle « pro » à la main, à un compte qui n'a pas encore de vitrine.
describe('compte déjà professionnel, sans vitrine : la même règle qu’un client', () => {
  const PRO_BOX = 'J’ai compris : ces informations seront publiques.';

  it.each([
    ['version publiée : la preuve part avec la vitrine', VERSION, VERSION],
    ['rien de publié : la vitrine se crée sans le champ', null, undefined],
  ])('%s', async (_, online, expected) => {
    const api = backend(online, 'pro');
    const user = await fill(api);
    expect(screen.getByRole('checkbox', { name: PRO_BOX })).toBeChecked();
    expect(screen.getByText(/tout le monde verra ce que vous y avez mis/)).toBeInTheDocument();
    // Il est déjà professionnel : rien ne parle de le devenir.
    expect(screen.queryByText(/devient professionnel|je deviens/)).not.toBeInTheDocument();
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]![FIELD]).toBe(expected);
    expect(api.reads).toBe(1);
  });

  it('sans la case cochée : rien n’est lu ni envoyé', async () => {
    const api = backend(VERSION, 'pro');
    const user = await fill(api);
    await user.click(screen.getByRole('checkbox', { name: PRO_BOX }));
    await create(user);
    expect(await screen.findByText(/Cochez la case/)).toBeInTheDocument();
    expect(api.reads).toBe(0);
    expect(api.sent).toEqual([]);
  });

  it.each([
    ['lecture en échec', /Votre vitrine n’est pas créée/, (api: Backend) => (api.failRead = true)],
    [
      'version à mettre à jour',
      /Mettez l’application à jour/,
      (api: Backend) => (api.online = '2027-03-01'),
    ],
  ])('%s : jamais de vitrine sans la preuve', async (_, said, break_) => {
    const api = backend(VERSION, 'pro');
    break_(api);
    const user = await fill(api);
    await create(user);
    await refused(said);
    expect(api.sent).toEqual([]);
    expect(name()).toHaveValue('Atelier Mariama');
  });
});
