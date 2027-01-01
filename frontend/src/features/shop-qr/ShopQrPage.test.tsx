/** Le QR code de la vitrine : l'afficher, le télécharger, l'imprimer, le renouveler (FE-049). */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient } from '@tanstack/react-query';
import { delay, http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { fakeClocks } from '../../test/clocks';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const QR = `${API}/api/v1/shops/7/qr/`;
const links = (version: number) => ({
  short_code: 'k7m2xq9d',
  short_url: 'https://boutik224.example/s/k7m2xq9d/',
  qr_url: `https://boutik224.example/q/7.${version}.JetonSigneSecret${version}/`,
  version,
  rotated_at: version === 1 ? null : '2027-01-01T10:00:00Z',
});
const fail = (code: string, status: number, headers = {}) =>
  HttpResponse.json(apiError(code, 'x'), { status, headers });

/** Vitrine et QR simulés. */
function account(status = 'active', role = 'pro') {
  let version = 1;
  const state = {
    reads: 0,
    rotations: 0,
    downloads: 0,
    /** Coupure : le QR code ne se lit plus. */
    down: false,
    rotate: () => HttpResponse.json(links(++version)),
    bump: () => ++version,
  };
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })),
    http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json({ ...exampleShop, status })),
    http.get(QR, () => {
      state.reads++;
      return state.down ? HttpResponse.error() : HttpResponse.json(links(version));
    }),
    http.post(`${QR}rotate/`, () => {
      state.rotations++;
      return state.rotate();
    }),
    http.get(`${QR}image.png`, () => {
      state.downloads++;
      return new HttpResponse(new Uint8Array([137, 80, 78, 71]), {
        headers: { 'Content-Type': 'image/png' },
      });
    }),
  );
  return state;
}

async function open() {
  // Les nouvelles tentatives des lectures n'attendent pas.
  const view = renderApp('/vitrine/qr', { withSession: true, sleep: async () => undefined });
  await screen.findByRole('heading', { level: 1, name: 'Mon QR code' });
  return { ...view, user: userEvent.setup() };
}
const code = () => screen.findByRole('img', { name: 'QR code de votre vitrine' });
const drawing = async () => (await code()).querySelector('path')!.getAttribute('d');
const button = (name: string) => screen.getByRole('button', { name });
const sheet = () => document.body.querySelector<HTMLElement>(':scope > [data-sheet]')!;

const urls = { createObjectURL: URL.createObjectURL, revokeObjectURL: URL.revokeObjectURL };
beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:qr');
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  Object.assign(URL, urls);
  vi.restoreAllMocks();
});

describe('afficher', () => {
  it('en grand, avec son usage d’aujourd’hui, sans rien promettre ni montrer le jeton', async () => {
    account();
    const { container } = await open();
    await code();
    const main = container.querySelector('main')!;
    expect(main).toHaveTextContent(/appareil photo d’un téléphone, il ouvre votre vitrine/);
    expect(main).not.toHaveTextContent(/passage|visite|fidélité|bientôt|JetonSigne/i);
    expect(screen.getByRole('link', { name: 'Retour à ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it('à l’ouverture, sans doute : aucune annonce, aucun focus déplacé', async () => {
    account();
    await open();
    await code();
    expect(screen.queryByText(/Vérification faite/)).not.toBeInTheDocument();
    expect(
      screen.queryAllByRole('status').filter((zone) => zone === document.activeElement),
    ).toEqual([]);
  });

  it.each(['registered', 'phone_verified'])(
    '%s : il n’ouvre rien avant la mise en ligne',
    async (s) => {
      account(s);
      const { container } = await open();
      await code();
      expect(container.querySelector('main')).toHaveTextContent(
        /Il n’ouvrira votre vitrine qu’une fois celle-ci en ligne/,
      );
      expect(screen.getByRole('link', { name: 'Mettre ma vitrine en ligne' })).toHaveAttribute(
        'href',
        '/vitrine',
      );
    },
  );

  it('suspendue : il n’ouvre rien pour l’instant', async () => {
    account('suspended');
    const { container } = await open();
    await code();
    expect(container.querySelector('main')).toHaveTextContent(/tant qu’elle est suspendue/);
  });

  it('fermée : plus de QR code, aucun appel', async () => {
    const state = account('closed');
    await open();
    expect(await screen.findByText(/elle n’a plus de QR code/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Imprimer' })).not.toBeInTheDocument();
    expect(state.reads).toBe(0);
  });

  it('compte remis en client : il reste disponible', async () => {
    account('active', 'client');
    await open();
    expect(await code()).toBeInTheDocument();
    expect(button('Renouveler le QR code')).toBeEnabled();
  });

  it('sans vitrine : invite à la créer', async () => {
    renderApp('/vitrine/qr', { withSession: true });
    expect(await screen.findByRole('link', { name: /Créer ma vitrine/ })).toBeInTheDocument();
  });

  it('trop de demandes : message et nouvel essai', async () => {
    account();
    server.use(http.get(QR, () => fail('rate_limited', 429, { 'Retry-After': '30' })));
    const { user } = await open();
    expect(await screen.findByRole('alert')).toHaveTextContent('30 secondes');
    server.use(http.get(QR, () => HttpResponse.json(links(1))));
    await user.click(button('Réessayer'));
    expect(await code()).toBeInTheDocument();
  });

  it('n’est gardé nulle part : relu à chaque ouverture, rien dans le stockage', async () => {
    const state = account();
    const { user, storage, tabStorage } = await open();
    await code();
    await user.click(screen.getByRole('link', { name: 'Retour à ma vitrine' }));
    await screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
    await user.click(screen.getByRole('link', { name: 'Mon QR code' }));
    await code();
    expect(state.reads).toBe(2);
    for (const store of [storage, tabStorage, localStorage, sessionStorage]) {
      const kept = Array.from({ length: store.length }, (_, i) => store.getItem(store.key(i)!));
      expect(kept.join()).not.toMatch(/JetonSigne/);
    }
    expect(state.downloads).toBe(0);
  });
});

describe('télécharger et imprimer', () => {
  it('télécharge l’image du serveur, nommée d’après la vitrine', async () => {
    const state = account();
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const { user } = await open();
    await code();
    await user.click(button('Télécharger'));
    expect(await screen.findByText('Image du QR code téléchargée.')).toBeInTheDocument();
    expect(state.downloads).toBe(1);
    const link = click.mock.contexts[0] as HTMLAnchorElement;
    expect(link.download).toBe('qr-atelier-mariama.png');
    expect(link.href).toBe('blob:qr');
  });

  it('téléchargement sans réseau : dit', async () => {
    account();
    server.use(http.get(`${QR}image.png`, () => HttpResponse.error()));
    const { user } = await open();
    await code();
    await user.click(button('Télécharger'));
    // La lecture est retentée avant d'échouer.
    expect(await screen.findByRole('alert', {}, { timeout: 4000 })).toHaveTextContent(
      /Pas de connexion/,
    );
  });

  it('imprime une feuille au nom de la vitrine, retirée en quittant la page', async () => {
    account();
    const print = vi.fn();
    window.print = print;
    const { user } = await open();
    const shown = await drawing();
    await waitFor(() => expect(sheet().querySelector('path')?.getAttribute('d')).toBe(shown));
    expect(sheet()).toHaveTextContent('Atelier Mariama');
    expect(sheet()).toHaveTextContent('Scannez pour voir notre vitrine');
    expect(sheet()).toHaveAttribute('aria-hidden', 'true');
    expect(document.body).toHaveAttribute('data-print-sheet');
    await user.click(button('Imprimer'));
    expect(print).toHaveBeenCalledOnce();
    await user.click(screen.getByRole('link', { name: 'Retour à ma vitrine' }));
    await screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
    expect(sheet()).toBeNull();
    expect(document.body).not.toHaveAttribute('data-print-sheet');
  });
});

describe('renouveler', () => {
  const dialog = () => screen.getByRole('alertdialog');
  const confirm = () => within(dialog()).getByRole('button', { name: 'Renouveler' });

  it('demande confirmation en disant ce qui cesse de marcher', async () => {
    const state = account();
    const { user } = await open();
    await code();
    await user.click(button('Renouveler le QR code'));
    expect(dialog()).toHaveTextContent('L’ancien QR code imprimé cessera de marcher');
    expect(dialog()).toHaveTextContent('Le lien de partage ne change pas');
    await user.click(within(dialog()).getByRole('button', { name: 'Annuler' }));
    expect(state.rotations).toBe(0);
    expect(button('Renouveler le QR code')).toHaveFocus();
  });

  it('confirmé : le nouveau code s’affiche et il faut le réimprimer', async () => {
    const state = account();
    const { user } = await open();
    const before = await drawing();
    await user.click(button('Renouveler le QR code'));
    await user.click(confirm());
    expect(await screen.findByText(/Nouveau QR code prêt. Imprimez-le/)).toBeInTheDocument();
    expect(await drawing()).not.toBe(before);
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(state.rotations).toBe(1);
  });

  it('réponse perdue alors que le code a changé : le nouveau est montré, sans second envoi', async () => {
    const state = account();
    state.rotate = () => {
      state.bump();
      return HttpResponse.error();
    };
    const { user } = await open();
    const before = await drawing();
    await user.click(button('Renouveler le QR code'));
    await user.click(confirm());
    expect(await screen.findByText(/Nouveau QR code prêt/)).toBeInTheDocument();
    expect(await drawing()).not.toBe(before);
    expect(state.rotations).toBe(1);
  });

  it('échec : l’ancien code reste, le message est dans la fenêtre', async () => {
    const state = account();
    state.rotate = () => fail('server_error', 500);
    const { user } = await open();
    const before = await drawing();
    await user.click(button('Renouveler le QR code'));
    await user.click(confirm());
    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(/Réessayez/);
    await user.click(within(dialog()).getByRole('button', { name: 'Annuler' }));
    expect(await drawing()).toBe(before);
  });
});

const online = () => act(async () => void window.dispatchEvent(new Event('online')));
const picture = () => screen.queryByRole('img', { name: 'QR code de votre vitrine' });

/** Le code est renouvelé, mais ni la réponse ni la relecture n'arrivent. */
async function lost() {
  const state = account();
  state.rotate = () => {
    state.bump();
    state.down = true;
    return HttpResponse.error();
  };
  const view = await open();
  const before = await drawing();
  await view.user.click(button('Renouveler le QR code'));
  await view.user.click(
    within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Renouveler' }),
  );
  await screen.findByText(/nous ne savons pas si le QR code a été renouvelé/);
  return { state, before, ...view };
}

describe('réponse et relecture perdues', () => {
  it('l’ancien code n’est plus montré, ni imprimable, ni renouvelable', async () => {
    const { state, container } = await lost();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(picture()).not.toBeInTheDocument();
    expect(sheet()).toBeNull();
    for (const name of ['Télécharger', 'Imprimer', 'Renouveler le QR code']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
    }
    const reads = state.reads;
    await act(() => delay(200));
    expect(state.reads).toBe(reads);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('le réseau revenu : le nouveau code, sans second renouvellement', async () => {
    const { state, before } = await lost();
    state.down = false;
    await online();
    expect(await drawing()).not.toBe(before);
    expect(state.rotations).toBe(1);
  });

  it('par le bouton « Vérifier »', async () => {
    const { state, user } = await lost();
    state.down = false;
    await user.click(button('Vérifier'));
    expect(await code()).toBeInTheDocument();
  });
});

describe('renouvelé ailleurs', () => {
  it('relu au retour sur la page', async () => {
    const state = account();
    await open();
    const before = await drawing();
    state.bump();
    await act(async () => {
      window.dispatchEvent(new Event('visibilitychange'));
    });
    await waitFor(async () => expect(await drawing()).not.toBe(before));
  });
});

describe('page quittée pendant le renouvellement', () => {
  it('le jeton n’est pas gardé en mémoire', async () => {
    const state = account();
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    const { user, visit } = await open();
    await code();
    server.use(
      http.post(`${QR}rotate/`, async () => {
        state.rotations++;
        await held;
        return HttpResponse.json(links(2));
      }),
    );
    const set = vi.spyOn(QueryClient.prototype, 'setQueryData');
    await user.click(button('Renouveler le QR code'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Renouveler' }),
    );
    await visit('/vitrine');
    // La page suivante est chargée à la demande : on attend qu'elle ait remplacé le QR code.
    await waitFor(() => expect(sheet()).toBeNull());
    release();
    await act(() => delay(100));
    expect(set.mock.calls.filter(([key]) => String(key).startsWith('shop-qr'))).toEqual([]);
  });
});

describe('session à reconnecter', () => {
  afterEach(() => vi.restoreAllMocks());

  it('« Télécharger » le dit', async () => {
    const clocks = fakeClocks();
    account();
    server.use(
      http.get(`${QR}image.png`, () => fail('invalid_token', 401)),
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        clocks.advance(60_000);
        return HttpResponse.error();
      }),
    );
    const { user } = await open();
    await code();
    await user.click(button('Télécharger'));
    expect(await screen.findByRole('button', { name: 'Se reconnecter' })).toBeInTheDocument();
  });
});

describe('doute levé sur le QR code', () => {
  it('renouvelé : le résultat est dit et reçoit le focus', async () => {
    const { state, user } = await lost();
    state.down = false;
    await user.click(button('Vérifier'));
    const said = await screen.findByText(/Nouveau QR code prêt/);
    await waitFor(() => expect(said.closest('[role="status"]')).toHaveFocus());
  });

  it('pas encore renouvelé : c’est dit sans l’affirmer définitif', async () => {
    const state = account();
    state.rotate = () => {
      state.down = true;
      return HttpResponse.error();
    };
    const { user } = await open();
    await code();
    await user.click(button('Renouveler le QR code'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Renouveler' }),
    );
    await screen.findByRole('button', { name: 'Vérifier' });
    state.down = false;
    await user.click(button('Vérifier'));
    const said = await screen.findByText(
      /renouvellement n’apparaît pas pour l’instant.*peut encore changer/,
    );
    // Dit à qui est déjà sur la page : la quitter et la rouvrir relit le code.
    expect(said).toHaveTextContent(/Avant de l’imprimer, quittez cette page puis rouvrez-la/);
    await waitFor(() => expect(said.closest('[role="status"]')).toHaveFocus());
  });

  it('le renouvellement arrive ensuite : le message suit le code affiché', async () => {
    const state = account();
    state.rotate = () => {
      state.down = true;
      return HttpResponse.error();
    };
    const { user } = await open();
    await code();
    await user.click(button('Renouveler le QR code'));
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Renouveler' }),
    );
    await screen.findByRole('button', { name: 'Vérifier' });
    state.down = false;
    await user.click(button('Vérifier'));
    await screen.findByText(/renouvellement n’apparaît pas pour l’instant/);
    const before = await drawing();
    state.bump();
    await act(async () => void window.dispatchEvent(new Event('visibilitychange')));
    await waitFor(async () => expect(await drawing()).not.toBe(before));
    expect(await screen.findByText(/Nouveau QR code prêt/)).toBeInTheDocument();
    expect(screen.queryByText(/n’apparaît pas pour l’instant/)).not.toBeInTheDocument();
  });
});
