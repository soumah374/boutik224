import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { axe } from 'vitest-axe';
import '../../i18n';
import { asDraft, asValidated, VERSION } from '../../test/legal';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import { memoryStorage, renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import { ConsentForm } from './ConsentForm';
import './legalTexts';
import { updateApp } from './updateApp';

vi.mock('./updateApp', () => ({ updateApp: vi.fn(() => Promise.resolve()) }));

type Pending = { document: 'terms' | 'privacy'; version: string };
const terms: Pending = { document: 'terms', version: VERSION };
const privacy: Pending = { document: 'privacy', version: VERSION };
const BOTH = [terms, privacy];

const TITLE = 'Avant de continuer';
const BOX = 'J’accepte les conditions d’utilisation et la politique de confidentialité.';
const ACCEPT = 'Accepter et continuer';

/** Le serveur : ce qui reste à accepter, les demandes reçues, la réponse à la prochaine. */
function backend(pending: Pending[] = BOTH, published = true) {
  const state = {
    legal: { published, pending },
    reads: 0,
    sent: [] as unknown[],
    failRead: false,
    accept: undefined as undefined | (() => Response),
  };
  server.use(
    http.get(`${API}/api/v1/me/`, () => {
      state.reads++;
      if (state.failRead) return HttpResponse.error();
      return HttpResponse.json({ ...exampleProfile, legal: state.legal });
    }),
    http.post(`${API}/api/v1/me/legal-acceptances/`, async ({ request }) => {
      state.sent.push(await request.json());
      if (state.accept) return state.accept();
      state.legal = { published: true, pending: [] };
      return HttpResponse.json(state.legal);
    }),
  );
  return state;
}

const refusal = (code: string, status = 409, headers?: Record<string, string>) =>
  HttpResponse.json(apiError(code, 'Refus.'), { status, ...(headers && { headers }) });

const open = (route = '/profil') => renderApp(route, { withSession: true });
// Premier affichage : des écrans différés sont chargés, plus d'une seconde sur une machine chargée.
const asked = () => screen.findByRole('heading', { level: 1, name: TITLE }, { timeout: 4000 });
const profile = () => screen.findByRole('heading', { level: 1, name: 'Mariama Diallo' });
const where = () => screen.getByTestId('location').textContent;

async function agree(box = BOX) {
  const user = userEvent.setup();
  await user.click(await screen.findByRole('checkbox', { name: box }));
  await user.click(screen.getByRole('button', { name: ACCEPT }));
  return user;
}

beforeEach(() => {
  asValidated();
  // L'accueil, où mènent les sorties, les demande.
  server.use(...referentialHandlers);
  vi.mocked(updateApp).mockClear();
});

describe('rien à demander', () => {
  it.each([
    ['rien de publié', [], false],
    ['tout accepté', [], true],
    ['publication retirée', BOTH, false],
  ])('%s : le parcours ne change pas', async (_, pending, published) => {
    const api = backend(pending, published);
    open();
    await profile();
    expect(where()).toBe('/profil');
    expect(api.sent).toEqual([]);
  });

  it('/accord ouvert à la main renvoie au profil', async () => {
    backend([]);
    open('/accord');
    await profile();
    expect(where()).toBe('/profil');
  });

  it('/accord sans session mène à la connexion', async () => {
    renderApp('/accord');
    await screen.findByLabelText('Numéro de téléphone');
  });
});

describe('demande d’accord', () => {
  it('montre les textes en attente, la case non cochée, et envoie les versions montrées', async () => {
    const api = backend();
    const { container } = open();
    await asked();
    expect(where()).toBe('/accord');
    expect(
      screen.getByRole('heading', { level: 2, name: 'Conditions d’utilisation' }),
    ).toBeVisible();
    expect(
      screen.getByRole('heading', { level: 2, name: 'Politique de confidentialité' }),
    ).toBeVisible();
    expect(screen.getByRole('heading', { level: 3, name: 'Le service' })).toBeVisible();
    expect(screen.getByRole('checkbox', { name: BOX })).not.toBeChecked();
    expect(await axe(container)).toHaveNoViolations();
    await agree();
    await profile();
    expect(where()).toBe('/profil');
    expect(api.sent).toEqual([{ terms_version: VERSION, privacy_version: VERSION }]);
  });

  it('sans la case cochée, rien n’est envoyé', async () => {
    const api = backend();
    open();
    await asked();
    await userEvent.setup().click(screen.getByRole('button', { name: ACCEPT }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Cochez la case pour continuer.');
    expect(screen.getByRole('checkbox', { name: BOX })).toHaveAttribute('aria-invalid', 'true');
    expect(api.sent).toEqual([]);
  });

  it.each([
    [terms, 'J’accepte les conditions d’utilisation.', { terms_version: VERSION }, 'Politique'],
    [
      privacy,
      'J’accepte la politique de confidentialité.',
      { privacy_version: VERSION },
      'Conditions',
    ],
  ])(
    'un seul texte en attente : lui seul est montré et envoyé (%o)',
    async (doc, box, body, other) => {
      const api = backend([doc]);
      open();
      await asked();
      expect(
        screen.queryByRole('heading', { level: 2, name: new RegExp(`^${other}`) }),
      ).not.toBeInTheDocument();
      await agree(box);
      await profile();
      expect(api.sent).toEqual([body]);
    },
  );

  it('retour à la page voulue après l’accord', async () => {
    backend();
    open('/vitrine');
    await asked();
    await agree();
    await waitFor(() => expect(where()).toBe('/vitrine'));
  });

  it('après la connexion, avant le profil', async () => {
    const api = backend();
    const user = userEvent.setup();
    renderApp('/connexion');
    await user.type(await screen.findByLabelText('Numéro de téléphone'), '620000000');
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    await user.type(await screen.findByLabelText('Code reçu par SMS'), '123456');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    await asked();
    await agree();
    await profile();
    expect(api.sent).toHaveLength(1);
  });

  it.each(['/', '/aide', '/conditions'])(
    'la page publique %s reste ouverte, sans lire le profil',
    async (path) => {
      const api = backend();
      open(path);
      await screen.findByRole('heading', { level: 1 });
      expect(where()).toBe(path);
      expect(api.reads).toBe(0);
      expect(api.sent).toEqual([]);
    },
  );

  // Cette page lit elle-même le profil : seule la demande d'accord est à vérifier.
  it('la page publique /vitrines reste ouverte', async () => {
    const api = backend();
    open('/vitrines');
    await screen.findByRole('heading', { level: 1 });
    await waitFor(() => expect(api.reads).toBe(1));
    expect(where()).toBe('/vitrines');
    expect(api.sent).toEqual([]);
  });

  it('publié pendant la visite : la page en cours n’est pas retirée, la suivante demande', async () => {
    const api = backend([], false);
    const view = open();
    await profile();
    api.legal = { published: true, pending: BOTH };
    await view.services.api.GET('/api/v1/me/');
    await view.visit('/profil#x');
    expect(screen.queryByRole('heading', { name: TITLE })).not.toBeInTheDocument();
  });
});

describe('sans accepter', () => {
  it('on peut se déconnecter', async () => {
    const api = backend();
    const { services } = open();
    await asked();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Se déconnecter' }));
    await waitFor(() => expect(where()).toBe('/'));
    expect(services.tokens.hasSession()).toBe(false);
    expect(api.sent).toEqual([]);
  });

  it('on peut supprimer son compte', async () => {
    const api = backend();
    let deleted = 0;
    server.use(
      http.delete(`${API}/api/v1/me/`, () => {
        deleted++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    open();
    await asked();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Supprimer mon compte' }));
    await user.click(screen.getByRole('checkbox', { name: /Je comprends/ }));
    await user.click(screen.getByRole('button', { name: 'Supprimer définitivement' }));
    await waitFor(() => expect(where()).toBe('/'));
    expect(deleted).toBe(1);
    expect(api.sent).toEqual([]);
  });

  it('hors ligne avant la lecture du profil : la déconnexion reste', async () => {
    backend();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    open('/accord');
    await asked();
    expect(screen.getByRole('status')).toHaveTextContent('Hors ligne');
    expect(screen.getByRole('button', { name: 'Se déconnecter' })).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});

describe('texte absent de l’application', () => {
  const newer: Pending = { document: 'privacy', version: '2027-03-01' };

  it.each([
    ['une version plus récente', [newer]],
    ['un seul des deux', [terms, newer]],
  ])('%s : mise à jour proposée, rien à accepter', async (_, pending) => {
    const api = backend(pending);
    const { container } = open();
    await screen.findByRole('heading', { level: 1, name: 'Mettez l’application à jour' });
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: ACCEPT })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Se déconnecter' })).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Mettre à jour' }));
    expect(updateApp).toHaveBeenCalledTimes(1);
    expect(api.sent).toEqual([]);
  });

  it('un projet n’est jamais proposé à l’accord, même à la bonne version', async () => {
    asDraft();
    const api = backend();
    open();
    await screen.findByRole('heading', { level: 1, name: 'Mettez l’application à jour' });
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(api.sent).toEqual([]);
  });
});

describe('refus et pannes', () => {
  async function tried(accept: () => Response, pending = BOTH) {
    const api = backend(pending);
    api.accept = accept;
    open();
    await asked();
    await agree(pending.length === 2 ? BOX : 'J’accepte les conditions d’utilisation.');
    return api;
  }

  it('texte changé : relu, case décochée, aucun renvoi tout seul', async () => {
    const api = await tried(() => refusal('legal_version_outdated'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Les textes ont changé');
    expect(screen.getByRole('checkbox', { name: BOX })).not.toBeChecked();
    await waitFor(() => expect(api.reads).toBe(2));
    expect(api.sent).toHaveLength(1);
  });

  it('texte manquant : le second est montré', async () => {
    const api = backend([terms]);
    api.accept = () => {
      api.legal = { published: true, pending: BOTH };
      return refusal('legal_document_missing');
    };
    open();
    await asked();
    await agree('J’accepte les conditions d’utilisation.');
    expect(await screen.findByRole('checkbox', { name: BOX })).not.toBeChecked();
    expect(screen.getByRole('alert')).toHaveTextContent('Les textes ont changé');
    expect(api.sent).toHaveLength(1);
  });

  it('plus rien de publié : on le dit, plus rien n’est demandé', async () => {
    const api = await tried(() => refusal('legal_not_published'));
    expect(await screen.findByRole('status')).toHaveTextContent('il n’y a rien à accepter');
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Continuer' }));
    await profile();
    expect(where()).toBe('/profil');
    expect(api.sent).toHaveLength(1);
  });

  it('trop de demandes : le délai est dit, sans boucle', async () => {
    const api = await tried(() => refusal('rate_limited', 429, { 'Retry-After': '600' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('10 minutes');
    expect(api.sent).toHaveLength(1);
    expect(where()).toBe('/accord');
  });

  it('hors ligne : rien n’est envoyé', async () => {
    const api = backend();
    open();
    await asked();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    await agree();
    expect(await screen.findByRole('alert')).toHaveTextContent('Hors ligne');
    expect(api.sent).toEqual([]);
    vi.restoreAllMocks();
  });

  /** La demande part, sa réponse se perd : `served` dit ce que le serveur a fait avant. */
  async function lost(served: (api: ReturnType<typeof backend>) => void) {
    const api = backend();
    api.accept = () => {
      served(api);
      return HttpResponse.error();
    };
    open();
    await asked();
    await agree();
    return api;
  }

  it('réponse perdue mais accord enregistré : le profil relu le dit', async () => {
    const api = await lost((server) => (server.legal = { published: true, pending: [] }));
    await profile();
    expect(api.sent).toHaveLength(1);
    expect(api.reads).toBeGreaterThan(1);
  });

  it.each([
    ['réponse perdue', () => HttpResponse.error()],
    ['erreur du serveur', () => refusal('server_error', 500)],
  ])('%s, rien d’enregistré : on le dit', async (_, accept) => {
    const api = await tried(accept);
    expect(await screen.findByRole('alert')).toHaveTextContent('pas été enregistré');
    expect(where()).toBe('/accord');
    expect(api.sent).toHaveLength(1);
  });

  it('relecture impossible : rien n’est affirmé, « Vérifier » tranche', async () => {
    const api = await lost((server) => (server.failRead = true));
    expect(
      await screen.findByText(/Nous ne savons pas si votre accord/, {}, { timeout: 8000 }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: ACCEPT })).not.toBeInTheDocument();
    api.failRead = false;
    api.legal = { published: true, pending: [] };
    await userEvent.setup().click(screen.getByRole('button', { name: 'Vérifier' }));
    await profile();
    expect(api.sent).toHaveLength(1);
  }, 15_000);

  it('un double appui n’envoie qu’une demande', async () => {
    const api = backend();
    api.accept = () => {
      api.legal = { published: true, pending: [] };
      return HttpResponse.json(api.legal);
    };
    open();
    await asked();
    const user = userEvent.setup();
    await user.click(screen.getByRole('checkbox', { name: BOX }));
    await user.dblClick(screen.getByRole('button', { name: ACCEPT }));
    await profile();
    expect(api.sent).toHaveLength(1);
  });

  it('les boutons de sortie restent après un refus', async () => {
    await tried(() => refusal('account_disabled', 403));
    const main = screen.getByRole('main');
    expect(await within(main).findByRole('alert')).toHaveTextContent('désactivé');
    expect(within(main).getByRole('button', { name: 'Se déconnecter' })).toBeInTheDocument();
  });
});

describe('la case et l’envoi', () => {
  function Changing() {
    const [pending, setPending] = useState<Pending[]>([terms]);
    return (
      <>
        <button type="button" onClick={() => setPending(BOTH)}>
          relu
        </button>
        <ConsentForm pending={pending} />
      </>
    );
  }

  it('textes changés par une simple relecture : la case n’est plus cochée', async () => {
    const services = createServices({ storage: memoryStorage(), tabStorage: memoryStorage() });
    render(
      <MemoryRouter>
        <AppProviders services={services}>
          <Changing />
        </AppProviders>
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole('checkbox'));
    expect(screen.getByRole('checkbox')).toBeChecked();
    await user.click(screen.getByRole('button', { name: 'relu' }));
    expect(screen.getByRole('checkbox', { name: BOX })).not.toBeChecked();
  });

  it('deux envois du formulaire avant tout nouveau rendu du bouton : une seule demande', async () => {
    const api = backend();
    open();
    await asked();
    await userEvent.setup().click(screen.getByRole('checkbox', { name: BOX }));
    const form = screen.getByRole('checkbox', { name: BOX }).closest('form')!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    await profile();
    expect(api.sent).toHaveLength(1);
  });
});

describe('publication en cours : jamais sans issue', () => {
  const POSTPONE = 'Continuer pour le moment';
  const newer: Pending = { document: 'privacy', version: '2027-03-01' };
  const older: Pending = { document: 'privacy', version: '2026-06-01' };

  it.each([
    ['version absente de l’application', [newer]],
    ['version en projet dans l’application', BOTH],
  ])('%s : on continue sans rien accepter', async (name, pending) => {
    if (name.includes('projet')) asDraft();
    const api = backend(pending);
    const { visit } = open();
    await screen.findByRole('heading', { level: 1, name: 'Mettez l’application à jour' });
    await userEvent.setup().click(screen.getByRole('button', { name: POSTPONE }));
    await profile();
    expect(where()).toBe('/profil');
    await visit('/profil#x');
    expect(where()).toBe('/profil#x');
    expect(api.sent).toEqual([]);
  });

  it('application en avance sur le serveur : pas de mise à jour à proposer', async () => {
    const api = backend([older]);
    open();
    await screen.findByRole('heading', { level: 1, name: 'Les textes changent' });
    expect(screen.queryByRole('button', { name: 'Mettre à jour' })).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: POSTPONE }));
    await profile();
    expect(api.sent).toEqual([]);
  });

  it('le report ne survit pas au changement de session : on redemande au même compte', async () => {
    backend([older]);
    const { services, visit } = open();
    await screen.findByRole('heading', { level: 1, name: 'Les textes changent' });
    await userEvent.setup().click(screen.getByRole('button', { name: POSTPONE }));
    await profile();
    // Nouvelle connexion (ici ou dans un autre onglet), même compte et mêmes textes attendus.
    act(() => services.tokens.set({ access: 'a9', refresh: 'r9' }));
    await visit('/profil#x');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Les textes changent' }),
    ).toBeInTheDocument();
  });

  it('dès que le texte demandé peut être montré, il est redemandé', async () => {
    const api = backend([older]);
    const { services, visit } = open();
    await screen.findByRole('heading', { level: 1, name: 'Les textes changent' });
    await userEvent.setup().click(screen.getByRole('button', { name: POSTPONE }));
    await profile();
    expect(services.consentPostponed.key).toBeDefined();
    // Le profil est relu avec sa modification : les textes attendus ne sont plus les mêmes.
    api.legal = { published: true, pending: BOTH };
    server.use(
      http.patch(`${API}/api/v1/me/`, () =>
        HttpResponse.json({ ...exampleProfile, legal: api.legal }),
      ),
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Enregistrer/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Enregistrer/ })).toBeEnabled());
    await visit('/vitrine');
    await asked();
  });
});

describe('profil arrivé tard', () => {
  it('une page déjà saisie n’est pas retirée ; la suivante demande', async () => {
    let answer!: () => void;
    const late = new Promise<void>((resolve) => (answer = resolve));
    server.use(
      http.get(`${API}/api/v1/me/`, async () => {
        await late;
        return HttpResponse.json({
          ...exampleProfile,
          role: 'pro',
          legal: { published: true, pending: BOTH },
        });
      }),
      http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)),
    );
    const { visit } = open('/vitrine/modifier');
    const name = await screen.findByLabelText('Nom de la vitrine');
    await userEvent.setup().type(name, ' saisi');
    await act(async () => {
      answer();
      await new Promise((resolve) => setTimeout(resolve, 100));
    });
    expect(where()).toBe('/vitrine/modifier');
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue(`${exampleShop.name} saisi`);
    await visit('/profil');
    await asked();
  });
});

describe('doute gardé d’une page à l’autre', () => {
  it('réponse et relecture perdues : encore « à vérifier » au retour, levé avec le réseau', async () => {
    const api = backend();
    api.accept = () => {
      api.failRead = true;
      return HttpResponse.error();
    };
    const { visit } = open();
    await asked();
    await agree();
    await screen.findByText(/Nous ne savons pas si votre accord/, {}, { timeout: 8000 });
    await visit('/aide');
    await visit('/accord');
    expect(await screen.findByText(/Nous ne savons pas si votre accord/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: ACCEPT })).not.toBeInTheDocument();
    api.failRead = false;
    fireEvent(window, new Event('online'));
    // Rien n'avait été enregistré : on le dit, et on redemande.
    expect(await screen.findByText(/n’a pas été enregistré/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: ACCEPT })).toBeInTheDocument();
    expect(api.sent).toHaveLength(1);
  }, 20_000);
});
