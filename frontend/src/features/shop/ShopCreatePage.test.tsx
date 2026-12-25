import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const me = (role: string) =>
  http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role }));

beforeEach(() => {
  server.use(
    me('pro'),
    ...referentialHandlers,
    http.get(`${API}/api/v1/shops/mine/`, () =>
      HttpResponse.json(apiError('not_found', 'Aucune vitrine.'), { status: 404 }),
    ),
  );
});

async function openForm() {
  const view = renderApp('/vitrine/nouvelle', { withSession: true });
  await screen.findByLabelText('Nom de la vitrine');
  return { ...view, user: userEvent.setup() };
}

type User = ReturnType<typeof userEvent.setup>;

async function fillValid(user: User) {
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier Mariama');
  await user.click(screen.getByRole('checkbox', { name: 'Couture et stylisme' }));
  await user.selectOptions(screen.getByLabelText('Commune'), 'kaloum');
  await user.selectOptions(screen.getByLabelText('Quartier'), 'kaloum-almamya');
  await user.type(screen.getByLabelText('Latitude'), '9.5092');
  await user.type(screen.getByLabelText('Longitude'), '-13.7122');
  await user.click(screen.getByRole('button', { name: 'Ajouter une plage le lundi' }));
  await user.type(screen.getByLabelText('Lundi, plage 1, ouverture'), '08:00');
  await user.type(screen.getByLabelText('Lundi, plage 1, fermeture'), '18:00');
  await user.type(screen.getByLabelText('Téléphone'), '622 12 34 56');
  await user.type(screen.getByLabelText('WhatsApp'), '+224 622 12 34 56');
}

const submit = (user: User) => user.click(screen.getByRole('button', { name: 'Créer ma vitrine' }));

function mockGeolocation(impl: Geolocation['getCurrentPosition'] | undefined) {
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: impl ? { getCurrentPosition: impl } : undefined,
  });
}

afterEach(() => mockGeolocation(undefined));

describe('Création de la vitrine', () => {
  it('affiche un squelette pendant le chargement des référentiels, puis le formulaire sans violation axe', async () => {
    server.use(
      http.get(`${API}/api/v1/ref/communes/`, async () => {
        await delay(200);
        return HttpResponse.json([]);
      }),
    );
    const view = renderApp('/vitrine/nouvelle', { withSession: true });
    expect(await screen.findByRole('status', { name: 'Chargement du formulaire' })).toBeVisible();
    await screen.findByLabelText('Nom de la vitrine');
    expect(await axe(view.container)).toHaveNoViolations();
  });

  it('propose de réessayer quand les référentiels ne se chargent pas', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/ref/trades/`, () => {
        calls++;
        return calls < 2
          ? HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 })
          : HttpResponse.json([{ code: 'couture', name: 'Couture et stylisme' }]);
      }),
    );
    renderApp('/vitrine/nouvelle', { withSession: true });
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByLabelText('Nom de la vitrine')).toBeInTheDocument();
  });

  it('envoie la vitrine saisie puis affiche « Ma vitrine »', async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(exampleShop, { status: 201 });
      }),
    );
    const { user } = await openForm();
    await fillValid(user);
    await submit(user);
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(body).toEqual({
      name: 'Atelier Mariama',
      trades: ['couture'],
      quartier: 'kaloum-almamya',
      location: { lat: 9.5092, lng: -13.7122 },
      opening_hours: { mon: [['08:00', '18:00']] },
      phone: '622 12 34 56',
      whatsapp: '622 12 34 56',
    });
  });

  it('envoie la description quand elle est saisie', async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(exampleShop, { status: 201 });
      }),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    await user.type(screen.getByLabelText('Description'), 'Robes et retouches');
    await submit(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(body).toEqual({ name: 'Atelier', description: 'Robes et retouches' });
  });

  it("n'envoie que le nom quand le reste est vide", async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(exampleShop, { status: 201 });
      }),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    await submit(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(body).toEqual({ name: 'Atelier' });
  });

  it("refuse un nom vide, affiche l'erreur sous le champ et y place le focus", async () => {
    const { user } = await openForm();
    await submit(user);
    const name = screen.getByLabelText('Nom de la vitrine');
    expect(name).toHaveAccessibleDescription('Saisissez le nom de votre vitrine.');
    expect(name).toHaveAttribute('aria-invalid', 'true');
    await waitFor(() => expect(name).toHaveFocus());
  });

  it('limite le nombre de métiers à 5', async () => {
    const { user } = await openForm();
    for (const name of ['Couture et stylisme', 'Coiffure', 'Menuiserie', 'Maçonnerie', 'Soudure']) {
      await user.click(screen.getByRole('checkbox', { name }));
    }
    expect(screen.getByRole('checkbox', { name: 'Mécanique' })).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: 'Soudure' }));
    expect(screen.getByRole('checkbox', { name: 'Mécanique' })).toBeEnabled();
  });

  it('ne propose que les quartiers de la commune choisie', async () => {
    const { user } = await openForm();
    const quartier = screen.getByLabelText('Quartier');
    expect(quartier).toBeDisabled();
    await user.selectOptions(screen.getByLabelText('Commune'), 'kaloum');
    expect(
      within(quartier)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Choisir un quartier', 'Almamya', 'Boulbinet']);
    await user.selectOptions(quartier, 'kaloum-boulbinet');
    await user.selectOptions(screen.getByLabelText('Commune'), 'matam');
    expect(quartier).toHaveValue('');
  });

  it.each([
    ['latitude hors de la Guinée', '48.85', '-13.7', 'Latitude'],
    ['longitude hors de la Guinée', '9.5', '2.35', 'Longitude'],
    ['coordonnée illisible', 'abc', '-13.7', 'Latitude'],
  ])('refuse une %s', async (_label, lat, lng, field) => {
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    await user.type(screen.getByLabelText('Latitude'), lat);
    await user.type(screen.getByLabelText('Longitude'), lng);
    await submit(user);
    const input = screen.getByLabelText(field);
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription(/Guinée|nombre/);
  });

  it('accepte la virgule décimale', async () => {
    let body: { location?: unknown } = {};
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        body = (await request.json()) as typeof body;
        return HttpResponse.json(exampleShop, { status: 201 });
      }),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    await user.type(screen.getByLabelText('Latitude'), '9,5');
    await user.type(screen.getByLabelText('Longitude'), '-13,7');
    await submit(user);
    await screen.findByRole('heading', { name: 'Atelier Mariama' });
    expect(body.location).toEqual({ lat: 9.5, lng: -13.7 });
  });

  it('exige les deux coordonnées ou aucune', async () => {
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    await user.type(screen.getByLabelText('Latitude'), '9.5');
    await submit(user);
    expect(screen.getByLabelText('Longitude')).toHaveAttribute('aria-invalid', 'true');
  });

  describe('horaires', () => {
    it("ajoute jusqu'à 3 plages par jour et permet d'en supprimer", async () => {
      const { user } = await openForm();
      const add = () => screen.getByRole('button', { name: 'Ajouter une plage le mardi' });
      await user.click(add());
      await user.click(add());
      await user.click(add());
      expect(screen.getByLabelText('Mardi, plage 3, fermeture')).toBeInTheDocument();
      expect(add()).toBeDisabled();
      await user.click(screen.getByRole('button', { name: 'Supprimer la plage 2 du mardi' }));
      expect(screen.queryByLabelText('Mardi, plage 3, fermeture')).not.toBeInTheDocument();
      expect(add()).toBeEnabled();
    });

    it("refuse une fermeture avant l'ouverture et met le focus sur la plage", async () => {
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
      await user.click(screen.getByRole('button', { name: 'Ajouter une plage le jeudi' }));
      await user.type(screen.getByLabelText('Jeudi, plage 1, ouverture'), '18:00');
      await user.type(screen.getByLabelText('Jeudi, plage 1, fermeture'), '08:00');
      await submit(user);
      const input = screen.getByLabelText('Jeudi, plage 1, ouverture');
      expect(input).toHaveAttribute('aria-invalid', 'true');
      expect(input).toHaveAccessibleDescription(
        "Jeudi : l'heure de fermeture doit suivre celle d'ouverture.",
      );
      await waitFor(() => expect(input).toHaveFocus());
    });

    it('refuse une plage incomplète', async () => {
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
      await user.click(screen.getByRole('button', { name: 'Ajouter une plage le lundi' }));
      await submit(user);
      expect(screen.getByLabelText('Lundi, plage 1, ouverture')).toHaveAccessibleDescription(
        "Lundi : renseignez les heures d'ouverture et de fermeture.",
      );
    });
  });

  describe('position', () => {
    it('remplit latitude et longitude avec « Utiliser ma position »', async () => {
      mockGeolocation((success) =>
        success({
          coords: { latitude: 9.5123456789, longitude: -13.70123 },
        } as GeolocationPosition),
      );
      const { user } = await openForm();
      await user.click(screen.getByRole('button', { name: 'Utiliser ma position' }));
      expect(screen.getByLabelText('Latitude')).toHaveValue('9.512346');
      expect(screen.getByLabelText('Longitude')).toHaveValue('-13.70123');
    });

    it("explique le refus d'accès à la position", async () => {
      mockGeolocation((_ok, error) =>
        error?.({ code: 1, message: 'denied' } as GeolocationPositionError),
      );
      const { user } = await openForm();
      await user.click(screen.getByRole('button', { name: 'Utiliser ma position' }));
      expect(await screen.findByRole('alert')).toHaveTextContent('position');
      expect(screen.getByLabelText('Latitude')).toHaveValue('');
    });

    it('signale une position indisponible', async () => {
      mockGeolocation((_ok, error) =>
        error?.({ code: 2, message: 'unavailable' } as GeolocationPositionError),
      );
      const { user } = await openForm();
      await user.click(screen.getByRole('button', { name: 'Utiliser ma position' }));
      expect(await screen.findByRole('alert')).toHaveTextContent('Position introuvable');
    });

    it("n'affiche pas le bouton quand le navigateur ne sait pas géolocaliser", async () => {
      mockGeolocation(undefined);
      await openForm();
      expect(
        screen.queryByRole('button', { name: 'Utiliser ma position' }),
      ).not.toBeInTheDocument();
      expect(screen.getByLabelText('Latitude')).toBeInTheDocument();
    });
  });

  describe("réponses d'erreur de l'API", () => {
    const failWith = (status: number, body: object) =>
      server.use(http.post(`${API}/api/v1/shops/`, () => HttpResponse.json(body, { status })));

    it('affiche les erreurs 400 sous chaque champ et place le focus sur le premier', async () => {
      failWith(
        400,
        apiError('validation_error', 'Invalide.', {
          name: ['Ce champ est obligatoire.'],
          quartier: ['Quartier inconnu.'],
          phone: ['Numéro guinéen invalide.'],
          location: { lat: ['Hors de Guinée.'] },
          opening_hours: { mon: ['Plages qui se chevauchent.'] },
          trades: ['Métier inconnu : xyz.'],
        }),
      );
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
      await submit(user);
      expect(await screen.findByLabelText('Nom de la vitrine')).toHaveAccessibleDescription(
        'Ce champ est obligatoire.',
      );
      expect(screen.getByLabelText('Commune')).toBeInTheDocument();
      expect(screen.getByLabelText('Quartier')).toHaveAccessibleDescription('Quartier inconnu.');
      expect(screen.getByLabelText('Téléphone')).toHaveAccessibleDescription(
        'Indicatif +224 Numéro guinéen invalide.',
      );
      expect(screen.getByLabelText('Latitude')).toHaveAccessibleDescription('Hors de Guinée.');
      expect(
        screen.getByRole('checkbox', { name: 'Couture et stylisme' }),
      ).toHaveAccessibleDescription('Métier inconnu : xyz.');
      expect(screen.getByText('Plages qui se chevauchent.')).toBeInTheDocument();
      await waitFor(() => expect(screen.getByLabelText('Nom de la vitrine')).toHaveFocus());
    });

    it('corrige une erreur de champ dès que le champ est modifié', async () => {
      failWith(400, apiError('validation_error', 'Invalide.', { phone: ['Numéro invalide.'] }));
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
      await submit(user);
      const phone = await screen.findByLabelText('Téléphone');
      await waitFor(() => expect(phone).toHaveAttribute('aria-invalid', 'true'));
      await user.type(phone, '6');
      expect(phone).not.toHaveAttribute('aria-invalid', 'true');
    });

    it("explique qu'un compte non professionnel ne peut pas créer de vitrine (403)", async () => {
      failWith(403, apiError('not_professional', 'Réservé aux pros.'));
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
      await submit(user);
      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Seuls les comptes professionnels peuvent créer une vitrine.',
      );
    });

    it('redirige vers la vitrine existante (409 shop_exists)', async () => {
      failWith(409, apiError('shop_exists', 'Déjà une vitrine.'));
      const { user } = await openForm();
      // Créée depuis un autre appareil pendant la saisie.
      server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)));
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
      await submit(user);
      expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
      const notice = screen.getByText(/Vous avez déjà une vitrine/);
      expect(notice).toHaveAttribute('role', 'status');
    });

    it('indique le délai à attendre (429)', async () => {
      server.use(
        http.post(`${API}/api/v1/shops/`, () =>
          HttpResponse.json(apiError('rate_limited', 'Trop.'), {
            status: 429,
            headers: { 'Retry-After': '30' },
          }),
        ),
      );
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
      await submit(user);
      expect(await screen.findByRole('alert')).toHaveTextContent('30 secondes');
    });

    it('signale une erreur serveur et conserve la saisie', async () => {
      failWith(500, apiError('server_error', 'Erreur.'));
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
      await submit(user);
      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Le service rencontre un problème',
      );
      expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier');
    });

    it('bloque le bouton pendant un envoi lent (un seul appel)', async () => {
      let calls = 0;
      server.use(
        http.post(`${API}/api/v1/shops/`, async () => {
          calls++;
          await delay(300);
          return HttpResponse.json(exampleShop, { status: 201 });
        }),
      );
      const { user } = await openForm();
      await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
      await submit(user);
      const button = await screen.findByRole('button', { name: 'Création en cours…' });
      expect(button).toBeDisabled();
      await screen.findByRole('heading', { name: 'Atelier Mariama' });
      expect(calls).toBe(1);
    });
  });
});

describe('réseau', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
  });
  const offline = () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
  };

  it('hors ligne : dit qu’il faut le réseau, sans squelette sans fin', async () => {
    server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.error()));
    offline();
    renderApp('/vitrine/nouvelle', { withSession: true });
    expect(
      await screen.findByText('Il faut le réseau pour créer votre vitrine.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('status', { name: /^Chargement/ })).not.toBeInTheDocument();
  });

  it('lecture en échec puis coupure : le formulaire ouvert et la saisie restent', async () => {
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Mon atelier');
    offline();
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Mon atelier');
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
    await act(() => delay(50));
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Mon atelier');
  });

  it('une relecture qui exige de se reconnecter n’efface pas la saisie en cours', async () => {
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Atelier');
    let refreshes = 0;
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () =>
        HttpResponse.json(apiError('token_not_valid', 'x'), { status: 401 }),
      ),
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        refreshes++;
        // La réponse arrive après le délai de grâce : plus de renvoi, il faut se reconnecter.
        vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 60_000);
        return new HttpResponse(null, { status: 500 });
      }),
    );
    // Retour du réseau, longtemps après : la vitrine est relue.
    const later = Date.now() + 60_000;
    vi.spyOn(Date, 'now').mockReturnValue(later);
    offline();
    vi.restoreAllMocks();
    vi.spyOn(Date, 'now').mockReturnValue(later);
    act(() => void window.dispatchEvent(new Event('online')));
    await waitFor(() => expect(refreshes).toBe(1));
    await delay(50);
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier');
    expect(refreshes).toBe(1);
  });
});

const name = () => screen.queryByLabelText('Nom de la vitrine');
const noShop = () =>
  http.get(`${API}/api/v1/shops/mine/`, () =>
    HttpResponse.json(apiError('not_found', 'Aucune vitrine.'), { status: 404 }),
  );
const never = () => new Promise<never>(() => undefined);

describe('compte non professionnel : expliqué avant toute saisie', () => {
  it.each(['client', 'ambassador'])('rôle %s : ni formulaire ni envoi', async (role) => {
    server.use(me(role));
    const { container } = renderApp('/vitrine/nouvelle', { withSession: true });
    expect(
      await screen.findByText('Seuls les comptes professionnels peuvent créer une vitrine.'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('L’application ne permet pas encore de passer en compte professionnel.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toHaveAttribute('href', '/');
    expect(name()).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Créer ma vitrine' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('tant que le profil n’est pas connu : pas de champ à remplir', async () => {
    server.use(http.get(`${API}/api/v1/me/`, never));
    renderApp('/vitrine/nouvelle', { withSession: true });
    expect(
      await screen.findByRole('status', { name: 'Chargement du formulaire' }),
    ).toBeInTheDocument();
    await act(() => delay(50));
    expect(name()).not.toBeInTheDocument();
  });

  it('profil illisible : on le dit, puis « Réessayer » ouvre le formulaire', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    renderApp('/vitrine/nouvelle', { withSession: true });
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    expect(name()).not.toBeInTheDocument();
    server.use(me('pro'));
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByLabelText('Nom de la vitrine')).toBeInTheDocument();
  });
});

describe('professionnel qui a déjà une vitrine', () => {
  it('est conduit vers elle, sans formulaire vide', async () => {
    server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)));
    renderApp('/vitrine/nouvelle', { withSession: true });
    expect(await screen.findByRole('heading', { name: 'Atelier Mariama' })).toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/);
    expect(screen.getByText('Vous avez déjà une vitrine : la voici.')).toBeInTheDocument();
    expect(name()).not.toBeInTheDocument();
  });

  it('tant que la réponse n’est pas là : pas de champ à remplir', async () => {
    server.use(http.get(`${API}/api/v1/shops/mine/`, never));
    renderApp('/vitrine/nouvelle', { withSession: true });
    await screen.findByRole('status', { name: 'Chargement du formulaire' });
    await act(() => delay(100));
    expect(name()).not.toBeInTheDocument();
  });

  it('vitrine découverte après l’ouverture du formulaire : la saisie reste', async () => {
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Mon atelier');
    let reads = 0;
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () => {
        reads++;
        return HttpResponse.json(exampleShop);
      }),
    );
    act(() => void window.dispatchEvent(new Event('offline')));
    act(() => void window.dispatchEvent(new Event('online')));
    await waitFor(() => expect(reads).toBe(1));
    await delay(50);
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Mon atelier');
  });

  it('une relecture lente après l’ouverture ne remet pas le formulaire à zéro', async () => {
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    const { user } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'Mon atelier');
    let reads = 0;
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () => {
        reads++;
        return never();
      }),
    );
    act(() => void window.dispatchEvent(new Event('offline')));
    act(() => void window.dispatchEvent(new Event('online')));
    await waitFor(() => expect(reads).toBe(1));
    expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Mon atelier');
    server.use(noShop());
  });
});

it.each([
  ['créée', () => HttpResponse.json(exampleShop, { status: 201 })],
  ['déjà existante', () => HttpResponse.json(apiError('shop_exists', 'x'), { status: 409 })],
])('page quittée avant la réponse (%s) : l’adresse ne change pas', async (_name, answer) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let answered = false;
  server.use(
    http.post(`${API}/api/v1/shops/`, async () => {
      await held;
      answered = true;
      return answer();
    }),
  );
  const { user } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  await submit(user);
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  release();
  await waitFor(() => expect(answered).toBe(true));
  await act(() => delay(50));
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/cartes$/);
});

it('page quittée puis retrouvée avant la réponse : la vitrine créée s’affiche', async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  server.use(
    http.post(`${API}/api/v1/shops/`, async () => {
      await held;
      server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)));
      return HttpResponse.json(exampleShop, { status: 201 });
    }),
  );
  const { user, back } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  await submit(user);
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  await back();
  await screen.findByLabelText('Nom de la vitrine');
  release();
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
});

it('page retrouvée et saisie reprise avant la réponse : la saisie reste et complète la vitrine créée', async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let posts = 0;
  const patches: unknown[] = [];
  server.use(
    http.post(`${API}/api/v1/shops/`, async () => {
      posts++;
      await held;
      server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)));
      return HttpResponse.json(exampleShop, { status: 201 });
    }),
    http.patch(`${API}/api/v1/shops/7/`, async ({ request }) => {
      patches.push(await request.json());
      return HttpResponse.json(exampleShop);
    }),
  );
  const { user, back } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  await submit(user);
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  await back();
  await user.type(await screen.findByLabelText('Nom de la vitrine'), 'Atelier Bis');
  release();
  await act(() => delay(100));
  expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine\/nouvelle$/);
  expect(screen.getByLabelText('Nom de la vitrine')).toHaveValue('Atelier Bis');

  // La vitrine existe : un second envoi serait refusé et la saisie perdue.
  await submit(user);
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  expect(posts).toBe(1);
  expect(patches).toEqual([{ name: 'Atelier Bis' }]);
});

/** Premier envoi retenu ; `answer` y répond, les suivants reçoivent 409 si la vitrine existe. */
function holdCreation(answer: () => Response) {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const posts: unknown[] = [];
  const patches: unknown[] = [];
  let exists = false;
  server.use(
    http.post(`${API}/api/v1/shops/`, async ({ request }) => {
      posts.push(await request.json());
      if (posts.length > 1) {
        return exists
          ? HttpResponse.json(apiError('shop_exists', 'x'), { status: 409 })
          : HttpResponse.json(exampleShop, { status: 201 });
      }
      await held;
      const response = answer();
      exists = response.ok;
      if (exists) {
        server.use(http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(exampleShop)));
      }
      return response;
    }),
    http.patch(`${API}/api/v1/shops/7/`, async ({ request }) => {
      patches.push(await request.json());
      return HttpResponse.json(exampleShop);
    }),
  );
  return { posts, patches, release: () => release() };
}

it.each([
  [
    'créée : la suite la modifie',
    () => HttpResponse.json(exampleShop, { status: 201 }),
    [{ name: 'A' }],
    [{ name: 'Atelier Bis' }],
  ],
  [
    'refusée : la suite la crée',
    () => HttpResponse.json(apiError('validation_error', 'x'), { status: 400 }),
    [{ name: 'A' }, { name: 'Atelier Bis' }],
    [],
  ],
])('nouvel envoi avant la réponse du premier (%s)', async (_name, answer, sent, changed) => {
  const { posts, patches, release } = holdCreation(answer);
  const { user, back } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  await submit(user);
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await screen.findByRole('heading', { name: /cartes de fidélité/ });
  await back();
  await user.type(await screen.findByLabelText('Nom de la vitrine'), 'Atelier Bis');
  await submit(user);
  release();
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  expect(posts).toEqual(sent);
  expect(patches).toEqual(changed);
});

it('saisie reprise sans quitter la page : le second envoi ne porte que ce qui a changé', async () => {
  const { posts, patches, release } = holdCreation(() =>
    HttpResponse.json(exampleShop, { status: 201 }),
  );
  const { user } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  await submit(user);
  await user.type(screen.getByLabelText('Description'), 'Robes');
  release();
  await screen.findByText('Enregistré, sauf ce que vous avez saisi depuis.');
  await submit(user);
  await waitFor(() => expect(patches).toEqual([{ description: 'Robes' }]));
  expect(posts).toEqual([{ name: 'A' }]);
});

describe('session changée pendant qu’un envoi attend son tour', () => {
  /** Deux envois faits par la même personne ; le second attend la réponse du premier. */
  async function queueTwo(answer: () => Response) {
    const seen: string[] = [];
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    const record = (request: Request) =>
      seen.push(`${request.method} ${request.headers.get('Authorization')}`);
    server.use(
      http.post(`${API}/api/v1/shops/`, async ({ request }) => {
        record(request);
        await held;
        return answer();
      }),
      http.patch(`${API}/api/v1/shops/7/`, ({ request }) => {
        record(request);
        return HttpResponse.json(exampleShop);
      }),
    );
    const { user, back, services } = await openForm();
    await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
    await submit(user);
    await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
    await screen.findByRole('heading', { name: /cartes de fidélité/ });
    await back();
    await user.type(await screen.findByLabelText('Nom de la vitrine'), 'Seconde saisie');
    await submit(user);
    await waitFor(() => expect(seen).toEqual(['POST Bearer access-1']));
    return { seen, services, release: () => release() };
  }
  const created = () => HttpResponse.json(exampleShop, { status: 201 });
  const failed = () => HttpResponse.json(apiError('server_error', 'x'), { status: 500 });

  it.each([
    ['autre compte, premier envoi en échec', failed, true],
    ['autre compte, premier envoi réussi', created, true],
    ['fin de session, premier envoi en échec', failed, false],
    ['fin de session, premier envoi réussi', created, false],
  ])('%s : le second ne part pas', async (_name, answer, other) => {
    const { seen, services, release } = await queueTwo(answer);
    act(() => {
      services.tokens.clear();
      if (other) services.tokens.set({ access: 'access-2', refresh: 'refresh-2' });
    });
    release();
    await act(() => delay(150));
    expect(seen).toEqual(['POST Bearer access-1']);
  });
});

it('vitrine créée puis fermée ailleurs : la suite en crée une nouvelle', async () => {
  const { posts, patches, release } = holdCreation(() =>
    HttpResponse.json({ ...exampleShop, status: 'closed' }, { status: 201 }),
  );
  const { user } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  await submit(user);
  await user.type(screen.getByLabelText('Description'), 'Robes');
  release();
  await screen.findByText('Enregistré, sauf ce que vous avez saisi depuis.');
  await submit(user);
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(patches).toEqual([]);
});

it('vitrine venue d’ailleurs, découverte par une relecture : la saisie ne la modifie pas', async () => {
  server.use(
    http.get(`${API}/api/v1/shops/mine/`, () =>
      HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
    ),
  );
  const { posts, patches, release } = holdCreation(() =>
    HttpResponse.json(apiError('shop_exists', 'x'), { status: 409 }),
  );
  release();
  const { user } = await openForm();
  await user.type(screen.getByLabelText('Nom de la vitrine'), 'A');
  let reads = 0;
  server.use(
    http.get(`${API}/api/v1/shops/mine/`, () => {
      reads++;
      return HttpResponse.json(exampleShop);
    }),
  );
  act(() => void window.dispatchEvent(new Event('offline')));
  act(() => void window.dispatchEvent(new Event('online')));
  await waitFor(() => expect(reads).toBe(1));
  await act(() => delay(50));
  await submit(user);
  await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/vitrine$/));
  expect(posts).toHaveLength(1);
  expect(patches).toEqual([]);
});
