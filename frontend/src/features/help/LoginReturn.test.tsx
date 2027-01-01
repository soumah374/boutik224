/** FE-042, revue : l'aide depuis la connexion, le retour à l'étape quittée et la bonne réponse. */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleTokens, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

const OTP = `${API}/api/v1/auth/otp/`;
const VERIFY = `${API}/api/v1/auth/verify/`;
const HELP = 'Aide : code non reçu ou compte bloqué';
const RETURN = 'Revenir à la connexion';
const PHONE = '622123456';

let sms: number;
const verified: unknown[] = [];

beforeAll(() => Promise.all([import('./HelpPage'), import('../auth/LoginPage')]), 30_000);
beforeEach(() => {
  sms = 0;
  verified.length = 0;
  server.use(
    // L'accueil, où mène la page demandée avant la connexion.
    ...referentialHandlers,
    http.post(OTP, () => {
      sms++;
      return HttpResponse.json({ expires_in: 300, challenge_id: 'demande-1' }, { status: 202 });
    }),
  );
});

const phoneField = () => screen.findByLabelText('Numéro de téléphone');
const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));
const openHelp = async () => {
  await userEvent.click(await screen.findByRole('link', { name: HELP }));
  await screen.findByRole('heading', { level: 1, name: 'Aide et contact' });
};
const returnToLogin = async () =>
  userEvent.click((await screen.findAllByRole('link', { name: RETURN }))[0]!);
const address = () => screen.getByTestId('location').textContent;
const answer = (id: string) => document.getElementById(id) as HTMLDetailsElement;

async function toSmsStep() {
  await userEvent.type(await phoneField(), PHONE);
  await click('Recevoir le code');
  await screen.findByLabelText('Code reçu par SMS');
}
async function toTeamStep() {
  await userEvent.type(await phoneField(), PHONE);
  await click('J’ai un code de l’équipe');
  await screen.findByLabelText('Code donné par l’équipe');
}

/** Ni l'adresse ni le stockage du navigateur ne portent le numéro. */
function noNumberKept(storage: Storage, tabStorage: Storage) {
  for (const store of [storage, tabStorage]) {
    for (let i = 0; i < store.length; i++) {
      expect(store.getItem(store.key(i)!)).not.toContain(PHONE);
    }
  }
  expect(address()).not.toContain(PHONE);
}

describe('revenir à la connexion', () => {
  it('à la saisie du code du SMS, sans nouveau SMS, et le code s’envoie avec sa demande', async () => {
    server.use(
      http.post(VERIFY, async ({ request }) => {
        verified.push(await request.json());
        return HttpResponse.json(exampleTokens);
      }),
    );
    const { services, storage, tabStorage } = renderApp('/connexion');
    await toSmsStep();
    await openHelp();
    noNumberKept(storage, tabStorage);
    await returnToLogin();
    const code = await screen.findByLabelText('Code reçu par SMS');
    expect(screen.getByRole('button', { name: 'Renvoyer le code' })).toBeDisabled();
    noNumberKept(storage, tabStorage);
    expect(sms).toBe(1);
    await userEvent.type(code, '048213');
    await click('Se connecter');
    await waitFor(() => expect(services.tokens.hasSession()).toBe(true));
    expect(verified).toEqual([
      expect.objectContaining({ phone: PHONE, challenge_id: 'demande-1' }),
    ]);
    expect(services.loginResume.read()).toBeUndefined();
  });

  it('à la saisie du code de l’équipe', async () => {
    renderApp('/connexion');
    await toTeamStep();
    await openHelp();
    await returnToLogin();
    expect(await screen.findByLabelText('Code donné par l’équipe')).toBeVisible();
    expect(screen.getByText(/que l’équipe Boutik224 vous a donné pour le/)).toHaveTextContent(
      '+224 622 12 34 56',
    );
    expect(sms).toBe(0);
  });

  it('à l’étape du numéro, avec ce qui était saisi', async () => {
    const { storage, tabStorage } = renderApp('/connexion');
    await userEvent.type(await phoneField(), PHONE);
    await openHelp();
    noNumberKept(storage, tabStorage);
    await returnToLogin();
    expect(await phoneField()).toHaveDisplayValue(/622/);
    expect(sms).toBe(0);
  });

  it('une demande encore sans réponse n’est pas relancée', async () => {
    server.use(
      http.post(OTP, async () => {
        sms++;
        await delay('infinite');
        return new HttpResponse();
      }),
    );
    renderApp('/connexion');
    await userEvent.type(await phoneField(), PHONE);
    await click('Recevoir le code');
    await openHelp();
    await returnToLogin();
    await phoneField();
    expect(screen.getByRole('button', { name: 'Recevoir le code' })).toBeDisabled();
    expect(sms).toBe(1);
  });

  it('avec le retour du téléphone aussi', async () => {
    const { back } = renderApp('/connexion');
    await toSmsStep();
    await openHelp();
    await back();
    expect(await screen.findByLabelText('Code reçu par SMS')).toBeVisible();
    expect(sms).toBe(1);
  });

  it('un blocage reste en place', async () => {
    server.use(
      http.post(VERIFY, () =>
        HttpResponse.json(apiError('rate_limited', 'x'), {
          status: 429,
          headers: { 'Retry-After': '600' },
        }),
      ),
    );
    renderApp('/connexion');
    await toSmsStep();
    await userEvent.type(screen.getByLabelText('Code reçu par SMS'), '048213');
    await click('Se connecter');
    await screen.findByTestId('verify-wait');
    await openHelp();
    expect(address()).toBe('/aide#trop-d-essais');
    await returnToLogin();
    await screen.findByTestId('verify-wait');
    expect(screen.getByRole('button', { name: 'Se connecter' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Renvoyer le code' })).toBeDisabled();
  });

  it('« Changer de numéro » après un retour vide bien le champ', async () => {
    renderApp('/connexion');
    await toTeamStep();
    await openHelp();
    await returnToLogin();
    await click('Changer de numéro');
    expect(await phoneField()).toHaveDisplayValue('');
  });

  it('garde la page demandée avant la connexion', async () => {
    server.use(http.post(VERIFY, () => HttpResponse.json(exampleTokens)));
    renderApp({ pathname: '/connexion', state: { from: '/style-introuvable' } });
    await toTeamStep();
    await openHelp();
    await returnToLogin();
    await userEvent.type(await screen.findByLabelText('Code donné par l’équipe'), '048213');
    await click('Se connecter');
    // Adresse inconnue : renvoyée à l'accueil, et non au profil par défaut.
    await waitFor(() => expect(address()).toBe('/'));
  });

  it('le lien n’est proposé qu’à qui vient de la connexion', async () => {
    renderApp('/aide#code-non-recu');
    await screen.findByRole('heading', { level: 1, name: 'Aide et contact' });
    expect(screen.queryByRole('link', { name: RETURN })).not.toBeInTheDocument();
  });

  it('oublié à la déconnexion, y compris d’un autre compte', async () => {
    const { services } = renderApp('/aide');
    services.loginResume.save({ phone: PHONE, path: 'sms' });
    await screen.findByRole('heading', { level: 1 });
    act(() => services.tokens.set({ access: 'a', refresh: 'r' }));
    expect(services.loginResume.read()).toBeUndefined();
    services.loginResume.save({ phone: PHONE, path: 'sms' });
    act(() => services.tokens.clear());
    expect(services.loginResume.read()).toBeUndefined();
  });
});

describe('la réponse utile, avec les boutons visibles au retour', () => {
  const shows = async (id: string, ...buttons: string[]) => {
    await waitFor(() => expect(answer(id).open).toBe(true));
    for (const name of buttons) expect(answer(id).textContent).toContain(`« ${name} »`);
  };
  const saidButtons = (id: string) =>
    [...answer(id).textContent!.matchAll(/« ([^»]+) »/g)].map((match) => match[1]);
  /** Tout bouton cité par la réponse existe sur l'écran retrouvé. */
  async function everyButtonIsThere(id: string) {
    const said = saidButtons(id);
    await returnToLogin();
    await screen.findByRole('link', { name: HELP });
    for (const name of said) expect(screen.getByRole('button', { name })).toBeInTheDocument();
  }

  it('code du SMS', async () => {
    renderApp('/connexion');
    await toSmsStep();
    await openHelp();
    expect(address()).toBe('/aide#code-non-recu');
    await shows('code-non-recu', 'Renvoyer le code', 'J’ai un code de l’équipe');
    expect(answer('code-non-recu').textContent).toContain('5 minutes');
    await everyButtonIsThere('code-non-recu');
  });

  it('code de l’équipe', async () => {
    renderApp('/connexion');
    await toTeamStep();
    await openHelp();
    await shows('code-non-recu', 'Recevoir un code par SMS');
    expect(answer('code-non-recu').textContent).toContain('5 minutes');
    await everyButtonIsThere('code-non-recu');
  });

  it('numéro', async () => {
    renderApp('/connexion');
    await userEvent.type(await phoneField(), PHONE);
    await openHelp();
    expect(address()).toBe('/aide#se-connecter');
    expect(answer('code-non-recu').textContent).not.toContain('Renvoyer le code');
    expect(answer('code-non-recu').textContent).toContain('« Recevoir le code »');
    expect(answer('trop-d-essais').textContent).toContain('« J’ai un code de l’équipe »');
    expect(answer('trop-d-essais').textContent).toContain('5 minutes');
  });

  it('compte désactivé', async () => {
    server.use(
      http.post(VERIFY, () =>
        HttpResponse.json(apiError('account_disabled', 'x'), { status: 403 }),
      ),
    );
    renderApp('/connexion');
    await toSmsStep();
    await userEvent.type(screen.getByLabelText('Code reçu par SMS'), '048213');
    await click('Se connecter');
    await screen.findByText(/Ce compte est désactivé/);
    await openHelp();
    expect(address()).toBe('/aide#compte-desactive');
    await shows('compte-desactive');
    expect(
      within(answer('compte-desactive')).getByRole('link', { name: RETURN }),
    ).toBeInTheDocument();
  });
});

describe('numéro retenu pour l’aide', () => {
  it.each(['/profil', '/', '/vitrine/nouvelle'])(
    'oublié dès que l’on quitte l’aide pour %s',
    async (to) => {
      const { services, visit } = renderApp('/connexion');
      await toSmsStep();
      await openHelp();
      expect(services.loginResume.read()).toBeDefined();
      await visit(to);
      await waitFor(() => expect(services.loginResume.read()).toBeUndefined());
    },
  );

  it('gardé d’une réponse de l’aide à l’autre', async () => {
    const { services, visit } = renderApp('/connexion');
    await toSmsStep();
    await openHelp();
    await visit('/aide#code-non-recu');
    expect(services.loginResume.read()).toBeDefined();
  });

  it('effacé au retour sur la connexion', async () => {
    const { services } = renderApp('/connexion');
    await toSmsStep();
    await openHelp();
    await returnToLogin();
    await screen.findByLabelText('Code reçu par SMS');
    expect(services.loginResume.read()).toBeUndefined();
  });

  it('« Changer de numéro » vide le champ sans passer par l’aide', async () => {
    renderApp('/connexion');
    await toTeamStep();
    await click('Changer de numéro');
    expect(await phoneField()).toHaveDisplayValue('');
  });
});

describe('numéro oublié avant une redirection vers la connexion', () => {
  it('« Ouvrir mon profil » sans session : la connexion repart de zéro', async () => {
    const { visit } = renderApp('/connexion');
    await toSmsStep();
    await openHelp();
    await visit('/profil');
    expect(await phoneField()).toHaveDisplayValue('');
    expect(screen.queryByLabelText('Code reçu par SMS')).not.toBeInTheDocument();
  });
});
