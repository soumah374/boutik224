import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import '../../i18n';
import { asDraft, asValidated, VERSION } from '../../test/legal';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const versions = (publicProfile: string | null) => ({
  published: false,
  terms_version: null,
  privacy_version: null,
  public_profile_version: publicProfile,
});

function backend(publicProfile: string | null) {
  const state = {
    online: publicProfile,
    reads: 0,
    failRead: false,
    sent: [] as Record<string, unknown>[],
    refuse: undefined as string | undefined,
  };
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'client' })),
    http.get(`${API}/api/v1/legal/`, () => {
      state.reads++;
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

const BOX = /J’ai compris/;
const FIELD = 'public_profile_consent_version';

async function fill(api: ReturnType<typeof backend>) {
  const user = userEvent.setup();
  renderApp('/vitrine/nouvelle', { withSession: true });
  await user.type(await screen.findByLabelText('Nom de la vitrine'), 'Atelier Mariama');
  await waitFor(() => expect(api.reads).toBe(1));
  await user.click(screen.getByRole('checkbox', { name: BOX }));
  return user;
}
const create = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole('button', { name: 'Créer ma vitrine' }));

beforeEach(asValidated);

describe('accord sur les informations publiques', () => {
  it.each([
    ['la version en ligne est le texte montré', VERSION, VERSION],
    ['aucune version en ligne', null, undefined],
    ['une autre version en ligne', '2027-03-01', undefined],
  ])('%s', async (_, online, expected) => {
    const api = backend(online);
    const user = await fill(api);
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]![FIELD]).toBe(expected);
  });

  it('un projet n’est jamais envoyé comme accepté', async () => {
    asDraft();
    const api = backend(VERSION);
    const user = await fill(api);
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]).not.toHaveProperty(FIELD);
  });

  it('versions illisibles : la vitrine se crée comme avant', async () => {
    const api = backend(VERSION);
    api.failRead = true;
    const user = await fill(api);
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(1));
    expect(api.sent[0]).not.toHaveProperty(FIELD);
  });

  it('texte changé : versions relues, case décochée, nouvel accord demandé', async () => {
    const api = backend(VERSION);
    api.refuse = 'legal_version_outdated';
    const user = await fill(api);
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(/Le texte .* a changé\./);
    expect(screen.getByRole('checkbox', { name: BOX })).not.toBeChecked();
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier Mariama');
    await waitFor(() => expect(api.reads).toBe(2));
    expect(api.sent).toHaveLength(1);
    await user.click(screen.getByRole('checkbox', { name: BOX }));
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(2));
    expect(api.sent[1]![FIELD]).toBe(VERSION);
  });

  it('nouveau texte absent de l’application : on le dit, et rien n’est envoyé comme accepté', async () => {
    const api = backend(VERSION);
    api.refuse = 'legal_version_outdated';
    const user = await fill(api);
    api.online = '2027-03-01';
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('Mettez l’application à jour');
    await user.click(screen.getByRole('checkbox', { name: BOX }));
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(2));
    expect(api.sent[1]).not.toHaveProperty(FIELD);
  });

  it('plus publié : message clair, la vitrine se crée au second appui', async () => {
    const api = backend(VERSION);
    api.refuse = 'legal_not_published';
    const user = await fill(api);
    api.online = null;
    await create(user);
    expect(await screen.findByRole('alert')).toHaveTextContent('n’est plus demandé');
    await create(user);
    await waitFor(() => expect(api.sent).toHaveLength(2));
    expect(api.sent[1]).not.toHaveProperty(FIELD);
  });
});
