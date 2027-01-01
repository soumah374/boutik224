import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import { BRAND_NAME } from '../../config/brand';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { read } from '../../test/sources';
import { API, apiError, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import PublicShopPage from './PublicShopPage';

const SHOP = `${API}/api/v1/shops/7/`;
const activeShop = {
  ...exampleShop,
  status: 'active',
  opening_hours: {
    wed: [['08:00', '18:00']],
    thu: [['09:00', '13:00']],
  },
};
const serveShop = (patch: object = {}) =>
  server.use(http.get(SHOP, () => HttpResponse.json({ ...activeShop, ...patch })));
const failShop = (status: number, code: string, details: object = {}) =>
  server.use(http.get(SHOP, () => HttpResponse.json(apiError(code, 'x', details), { status })));

/** Mercredi 23 décembre 2026, 10 h à Conakry. */
const NOW = Date.parse('2026-12-23T10:00:00Z');

/** La vitrine telle que la version de production la construit : sans module de démonstration. */
function renderProduction(path = '/shops/7', storage = memoryStorage(), timeoutMs = 2000) {
  const services = createServices({ baseUrl: API, storage, timeoutMs });
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders services={services}>
        <Routes>
          <Route path="/shops/:shopId" element={<PublicShopPage demo={null} demoShop={null} />} />
        </Routes>
      </AppProviders>
    </MemoryRouter>,
  );
  return { ...view, services, storage };
}

const title = () => screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
const call = () => screen.queryByRole('link', { name: 'Appeler' });
const whatsapp = () => screen.queryByRole('link', { name: 'WhatsApp' });

function goOffline() {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
  act(() => void window.dispatchEvent(new Event('offline')));
}

beforeEach(() => {
  server.use(...referentialHandlers);
  serveShop();
  vi.spyOn(Date, 'now').mockReturnValue(NOW);
});
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
  Reflect.deleteProperty(navigator, 'share');
});

describe('vitrine publique', () => {
  it('nom, métiers, quartier, horaires, téléphone et contacts, sans compte', async () => {
    const auth: (string | null)[] = [];
    server.use(
      http.get(SHOP, ({ request }) => {
        auth.push(request.headers.get('Authorization'));
        return HttpResponse.json(activeShop);
      }),
    );
    const { container } = renderApp('/shops/7');
    await title();
    expect(await screen.findByText('Couture et stylisme')).toBeInTheDocument();
    expect(screen.getByText('Almamya, Kaloum')).toBeInTheDocument();
    expect(screen.getByText('Ouvert maintenant')).toBeInTheDocument();
    expect(screen.getByText('Ferme à 18:00')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Voir tous les horaires' }));
    const table = screen.getByRole('table', { name: 'Horaires' });
    expect(within(table).getAllByRole('row')).toHaveLength(7);
    expect(within(table).getByRole('row', { name: /Mercredi.*aujourd’hui.*08:00 – 18:00/ })).toBe(
      within(table).getAllByRole('row')[2],
    );
    expect(within(table).getByRole('row', { name: /Lundi Fermé/ })).toBeInTheDocument();
    expect(screen.getByText('+224 622 12 34 56')).toBeInTheDocument();
    expect(call()).toHaveAttribute('href', 'tel:+224622123456');
    expect(whatsapp()).toHaveAttribute('href', 'https://wa.me/224622123456');
    expect(whatsapp()).toHaveAttribute('rel', 'noopener noreferrer');
    expect(document.title).toBe(`Atelier Mariama – ${BRAND_NAME}`);
    expect(auth).toEqual([null]);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('description : sous le nom, comme sur le modèle, ses lignes gardées et sans HTML', async () => {
    serveShop({ description: 'Robes <b>sur mesure</b>\nRetouches' });
    const { container } = renderProduction();
    const name = await title();
    const text = screen.getByText(/Robes <b>sur mesure<\/b>/);
    expect(text.textContent).toBe('Robes <b>sur mesure</b>\nRetouches');
    expect(name.compareDocumentPosition(text)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(text.compareDocumentPosition(screen.getByText('Almamya, Kaloum'))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(container.querySelector('main b')).toBeNull();
    expect(read('src/features/shop-public/PublicShop.module.css')).toMatch(
      /\.description {[^}]*white-space: pre-line/,
    );
  });

  it('sans description : ni texte vide ni mention', async () => {
    serveShop({ description: '' });
    const { container } = renderProduction();
    await title();
    expect(container.querySelector('[data-description]')).toBeNull();
  });

  it('une seule action principale : « Appeler », sinon « WhatsApp »', async () => {
    const view = renderApp('/shops/7');
    await title();
    expect(call()).toHaveAttribute('data-primary', 'true');
    expect(whatsapp()).toHaveAttribute('data-primary', 'false');
    view.unmount();
    serveShop({ phone: '' });
    renderProduction();
    await title();
    expect(whatsapp()).toHaveAttribute('data-primary', 'true');
    expect(call()).not.toBeInTheDocument();
  });

  it('les contacts sont rangés avec la navigation, hors du contenu défilant', async () => {
    renderApp('/shops/7');
    await title();
    const contact = screen.getByRole('region', { name: 'Contacter' });
    expect(screen.getByRole('main')).not.toContainElement(contact);
    expect(contact.parentElement!.parentElement).toContainElement(
      screen.getByRole('navigation', { name: 'Navigation principale' }),
    );
  });

  it('champs absents : ni bouton mort ni section vide', async () => {
    serveShop({
      phone: '',
      whatsapp_url: null,
      location: null,
      opening_hours: {},
      quartier: null,
      commune: null,
      trades: [],
    });
    const { container, storage } = renderProduction();
    await title();
    // Les libellés des métiers arrivent après la vitrine, même quand elle n'en a aucun.
    // La copie locale écrite, la page en est prévenue au tour d'horloge suivant.
    await waitFor(() => expect(storage.length).toBeGreaterThan(0));
    await act(() => delay(0));
    expect(call()).not.toBeInTheDocument();
    expect(whatsapp()).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Contacter' })).not.toBeInTheDocument();
    expect(screen.getByText('Aucun numéro de contact renseigné.')).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /horaires/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Ouvert|Fermé maintenant/)).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Itinéraire' })).not.toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Métiers' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('itinéraire externe : un lien, rien de chargé avant l’appui, position dite approximative', async () => {
    serveShop({ photos: [] });
    renderProduction();
    await title();
    const route = screen.getByRole('link', { name: 'Itinéraire' });
    expect(route).toHaveAttribute(
      'href',
      'https://www.google.com/maps/dir/?api=1&destination=9.5092%2C-13.7122',
    );
    expect(route).toHaveAttribute('target', '_blank');
    expect(route).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByText(/elle peut être approximative/)).toBeInTheDocument();
    expect(document.querySelector('iframe, img')).toBeNull();
  });

  it.each([
    ['2026-12-23T19:00:00Z', 'Ouvre demain à 09:00'],
    ['2026-12-23T07:00:00Z', 'Ouvre à 08:00'],
    ['2026-12-25T10:00:00Z', 'Ouvre mercredi à 08:00'],
    ['2026-12-24T14:00:00Z', 'Ouvre mercredi à 08:00'],
  ])('fermé le %s : « %s »', async (date, next) => {
    vi.mocked(Date.now).mockReturnValue(Date.parse(date));
    renderProduction();
    await title();
    expect(screen.getByText('Fermé maintenant')).toBeInTheDocument();
    expect(screen.getByText(next)).toBeInTheDocument();
  });

  it('rouvre dans sept jours : « mercredi prochain », pas « mercredi »', async () => {
    serveShop({ opening_hours: { wed: [['08:00', '09:00']] } });
    renderProduction();
    await title();
    expect(screen.getByText('Ouvre mercredi prochain à 08:00')).toBeInTheDocument();
  });

  it('au clavier : partage, itinéraire, appel puis WhatsApp', async () => {
    const user = userEvent.setup();
    renderApp('/shops/7');
    await title();
    const share = screen.getByRole('button', { name: 'Partager' });
    share.focus();
    await user.tab();
    while (document.activeElement !== screen.getByRole('link', { name: 'Itinéraire' }))
      await user.tab();
    await user.tab();
    while (document.activeElement !== call()) await user.tab();
    await user.tab();
    expect(whatsapp()).toHaveFocus();
  });
});

describe('états', () => {
  it('chargement, puis « réseau lent » quand la réponse tarde', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.use(http.get(SHOP, () => new Promise<never>(() => undefined)));
    renderProduction('/shops/7', memoryStorage(), 60_000);
    expect(screen.getByRole('status', { name: 'Chargement de la vitrine' })).toBeInTheDocument();
    expect(screen.queryByText(/Réseau lent/)).not.toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(6000));
    expect(screen.getByText('Réseau lent. La vitrine arrive…')).toBeInTheDocument();
    vi.useRealTimers();
  });

  it('404 : vitrine introuvable, un chemin vers l’accueil, aucun contact', async () => {
    failShop(404, 'not_found');
    const { container } = renderApp('/shops/7');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Vitrine introuvable' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toHaveAttribute('href', '/');
    expect(screen.queryByRole('region', { name: 'Contacter' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Partager' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each(['abc', '0', '-1', '7.5', '1e3', '99999999999999999999'])(
    'adresse « /shops/%s » : introuvable, sans appel à l’API',
    async (id) => {
      let calls = 0;
      server.use(http.get(`${API}/api/v1/shops/:id/`, () => (calls++, HttpResponse.json({}))));
      renderProduction(`/shops/${id}`);
      expect(
        await screen.findByRole('heading', { name: 'Vitrine introuvable' }),
      ).toBeInTheDocument();
      expect(calls).toBe(0);
    },
  );

  it('429 : le délai est dit', async () => {
    failShop(429, 'rate_limited', { retry_after: 30 });
    renderProduction();
    expect(await screen.findByRole('alert')).toHaveTextContent('Réessayez dans 30 secondes');
  });

  it('500, puis « Réessayer » affiche la vitrine', async () => {
    failShop(500, 'server_error');
    renderProduction();
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    serveShop();
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await title();
  });

  it('réponse inexploitable : message, pas d’écran blanc', async () => {
    server.use(http.get(SHOP, () => HttpResponse.json({ surprise: true })));
    renderProduction();
    expect(await screen.findByRole('alert')).toHaveTextContent('Une erreur est survenue');
  });

  it('une vitrine qui ne serait pas active n’est ni montrée ni gardée', async () => {
    serveShop({ status: 'suspended' });
    const { storage } = renderProduction();
    expect(await screen.findByRole('heading', { name: 'Vitrine introuvable' })).toBeInTheDocument();
    expect(storage.getItem('boutik224.shops')).toBeNull();
  });
});

describe('hors ligne et copie gardée', () => {
  /** Une première visite, une heure plus tôt. */
  async function visited() {
    vi.mocked(Date.now).mockReturnValue(NOW - 3_600_000);
    const first = renderProduction();
    await title();
    first.unmount();
    vi.mocked(Date.now).mockReturnValue(NOW);
    return first.storage;
  }

  it('sans réseau : la dernière version consultée, datée, contacts compris', async () => {
    const storage = await visited();
    goOffline();
    server.use(http.get(SHOP, () => HttpResponse.error()));
    renderProduction('/shops/7', storage);
    await title();
    expect(
      screen.getByText('Version enregistrée sur ce téléphone le 23 décembre à 09:00.'),
    ).toBeInTheDocument();
    expect(call()).toHaveAttribute('href', 'tel:+224622123456');
  });

  it('sans réseau, pas d’« Itinéraire » : il ouvre un service en ligne', async () => {
    renderProduction();
    await title();
    expect(screen.getByRole('link', { name: 'Itinéraire' })).toBeInTheDocument();
    goOffline();
    expect(screen.queryByRole('link', { name: 'Itinéraire' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Position' })).not.toBeInTheDocument();
    expect(call()).toBeInTheDocument();
  });

  it('au démarrage de l’application, sans ouvrir de vitrine, les copies sont purgées', async () => {
    const storage = await visited();
    vi.mocked(Date.now).mockReturnValue(NOW + 68 * 24 * 3_600_000);
    expect(storage.getItem('boutik224.shops')).not.toBeNull();
    renderApp('/', { storage });
    expect(storage.getItem('boutik224.shops')).toBeNull();
  });

  it('erreur du service : la copie reste, avec la raison et « Réessayer »', async () => {
    const storage = await visited();
    failShop(500, 'server_error');
    renderProduction('/shops/7', storage);
    await title();
    expect(await screen.findByRole('alert')).toHaveTextContent('Le service rencontre un problème');
    expect(screen.getByText(/Version enregistrée/)).toBeInTheDocument();
    serveShop();
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    await waitFor(() => expect(screen.queryByText(/Version enregistrée/)).not.toBeInTheDocument());
  });

  it('vitrine retirée depuis : « introuvable » et copie effacée', async () => {
    const storage = await visited();
    failShop(404, 'not_found');
    renderProduction('/shops/7', storage);
    expect(await screen.findByRole('heading', { name: 'Vitrine introuvable' })).toBeInTheDocument();
    expect(call()).not.toBeInTheDocument();
    expect(storage.getItem('boutik224.shops')).toBeNull();
  });

  it('jamais consultée et sans réseau : on le dit', async () => {
    goOffline();
    server.use(http.get(SHOP, () => HttpResponse.error()));
    renderProduction();
    expect(
      await screen.findByText(
        'Hors ligne. Ouvrez cette vitrine une fois avec le réseau pour la revoir sans.',
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});

describe('session périmée', () => {
  it('la consultation n’envoie rien de la session et ne la perd pas', async () => {
    let refreshes = 0;
    server.use(
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        refreshes++;
        return HttpResponse.json(apiError('invalid_token', 'x'), { status: 401 });
      }),
    );
    const storage = memoryStorage({ 'boutik224.refresh': 'refresh-perime' });
    const { services } = renderApp('/shops/7', { storage });
    await title();
    expect(refreshes).toBe(0);
    expect(services.tokens.getRefresh()).toBe('refresh-perime');
  });
});

describe('partage', () => {
  const share = () => screen.getByRole('button', { name: 'Partager' });
  const url = `${window.location.origin}/shops/7`;
  const define = (name: 'share' | 'clipboard', value: unknown) =>
    Object.defineProperty(navigator, name, { configurable: true, value });

  async function ready() {
    const user = userEvent.setup();
    renderProduction();
    await title();
    return user;
  }

  it('partage du téléphone quand il existe', async () => {
    const native = vi.fn().mockResolvedValue(undefined);
    const user = await ready();
    define('share', native);
    await user.click(share());
    expect(native).toHaveBeenCalledWith({ title: 'Atelier Mariama', url });
    expect(screen.queryByText('Lien copié.')).not.toBeInTheDocument();
  });

  it('partage abandonné : ni copie ni message', async () => {
    const user = await ready();
    const copy = vi.fn();
    define('clipboard', { writeText: copy });
    define('share', vi.fn().mockRejectedValue(new DOMException('x', 'AbortError')));
    await user.click(share());
    expect(copy).not.toHaveBeenCalled();
  });

  it.each([
    ['absent', undefined],
    ['en échec', () => Promise.reject(new Error('x'))],
  ])('partage %s : le lien est copié', async (_name, native) => {
    const user = await ready();
    const copy = vi.fn().mockResolvedValue(undefined);
    define('clipboard', { writeText: copy });
    define('share', native);
    await user.click(share());
    expect(copy).toHaveBeenCalledWith(url);
    expect(await screen.findByText('Lien copié.')).toBeInTheDocument();
  });

  it('ni partage ni copie : le lien est affiché', async () => {
    const user = await ready();
    define('clipboard', undefined);
    await user.click(share());
    expect(await screen.findByText(`Copiez ce lien : ${url}`)).toBeInTheDocument();
  });
});

describe('ce que l’API ne fournit pas', () => {
  it('production sans photo : ni image, ni avis, ni badge, ni « bientôt »', async () => {
    serveShop({ photos: [] });
    const { container } = renderProduction();
    await title();
    expect(container.textContent).not.toMatch(/démonstration|bientôt|avis|réalisations|Pro\b/i);
    expect(container.innerHTML).not.toContain('facade');
    expect(document.querySelector('img')).toBeNull();
  });

  it('démonstration : avis et badges, dits fictifs par le pied de page', async () => {
    const { container } = renderApp('/shops/7');
    await title();
    expect(
      await screen.findByRole('heading', { name: 'Avis de démonstration' }),
    ).toBeInTheDocument();
    // Les réalisations viennent de l'API : aucune, donc aucun exemple.
    expect(screen.queryByRole('heading', { name: 'Réalisations' })).not.toBeInTheDocument();
    expect(await screen.findByText(/Données de démonstration ·/)).toBeInTheDocument();
    // Une vitrine de l'API n'a pas d'annonces : on n'en invente pas.
    expect(screen.queryByRole('heading', { name: 'Ses annonces' })).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('emplacement de la photo', () => {
  const slot = () => document.querySelector('[data-photo-slot]')!;

  it('sans photo : motif et pictogramme du métier, décoratifs, rien qui semble charger', async () => {
    serveShop({ photos: [] });
    renderProduction();
    await title();
    expect(slot()).toHaveAttribute('aria-hidden', 'true');
    expect(slot().querySelector('.lucide-scissors')).not.toBeNull();
    expect(slot().querySelector('pattern')).not.toBeNull();
    expect(slot().querySelector('img, .skeleton, [role="status"]')).toBeNull();
    expect(slot()).toHaveTextContent('');
  });

  it('métier inconnu : une échoppe', async () => {
    serveShop({ trades: [], photos: [] });
    renderProduction();
    await title();
    expect(slot().querySelector('.lucide-store')).not.toBeNull();
  });

  it('un seul motif sur l’écran, dans l’application', async () => {
    renderApp('/shops/7', {});
    await title();
    await screen.findByText(/Données de démonstration ·/);
    expect(document.querySelectorAll('svg pattern')).toHaveLength(1);
  });
});

describe('horaires repliés', () => {
  it('le jour courant seul, puis toute la semaine à la demande, et retour', async () => {
    const user = userEvent.setup();
    const { container } = renderProduction();
    await title();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.getByText('08:00 – 18:00').closest('p')).toHaveTextContent(
      'Aujourd’hui : 08:00 – 18:00',
    );
    const more = screen.getByRole('button', { name: 'Voir tous les horaires' });
    expect(more).toHaveAttribute('aria-expanded', 'false');
    await user.click(more);
    expect(screen.getByRole('table', { name: 'Horaires' })).toBeInTheDocument();
    expect(more).toHaveAttribute('aria-expanded', 'true');
    expect(more).toHaveTextContent('Masquer les horaires');
    expect(await axe(container)).toHaveNoViolations();
    await user.click(more);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('jour sans plage : « fermé aujourd’hui »', async () => {
    vi.mocked(Date.now).mockReturnValue(Date.parse('2026-12-25T10:00:00Z'));
    renderProduction();
    await title();
    expect(screen.getByText(/^Aujourd’hui :/)).toHaveTextContent('Aujourd’hui : Fermé');
  });

  it.each([
    [{ wed: [['00:00', '23:59']], thu: [['00:00', '12:00']] }, 'Ferme demain à 12:00'],
    [
      { wed: [['00:00', '23:59']], thu: [['00:00', '23:59']], fri: [['00:00', '12:00']] },
      'Ferme vendredi à 12:00',
    ],
  ])('ouvert au-delà d’aujourd’hui : %j', async (opening_hours, text) => {
    serveShop({ opening_hours });
    renderProduction();
    await title();
    expect(screen.getByText(text)).toBeInTheDocument();
  });

  it('ouvert toute la semaine : « 24 h sur 24 »', async () => {
    serveShop({
      opening_hours: Object.fromEntries(
        ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((d) => [d, [['00:00', '23:59']]]),
      ),
    });
    renderProduction();
    await title();
    expect(screen.getByText('24 h sur 24')).toBeInTheDocument();
  });
});

describe('démonstration : aucun appel vers un vrai numéro', () => {
  const render_ = () => {
    const services = createServices({ baseUrl: API, storage: memoryStorage(), timeoutMs: 2000 });
    return render(
      <MemoryRouter initialEntries={['/shops/7']}>
        <AppProviders services={services}>
          <Routes>
            <Route path="/shops/:shopId" element={<PublicShopPage demo={null} fictitious />} />
          </Routes>
        </AppProviders>
      </MemoryRouter>,
    );
  };

  it('numéro au format fictif, boutons sans lien, et on dit pourquoi', async () => {
    const user = userEvent.setup();
    const { container } = render_();
    await title();
    expect(screen.getByText('+224 6XX XX XX XX')).toBeInTheDocument();
    expect(container.innerHTML).not.toMatch(/622|tel:|wa\.me/);
    expect(screen.queryByRole('link', { name: 'Appeler' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Appeler' }));
    expect(
      screen.getByText('Numéro fictif : aucun appel dans cette version d’essai.'),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'WhatsApp' }));
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('gardes', () => {
  it('le titre de l’onglet est rendu à la marque en quittant la vitrine', async () => {
    const view = renderProduction();
    await title();
    view.unmount();
    expect(document.title).toBe(BRAND_NAME);
  });

  it('« ouvert » est recalculé sans recharger la page', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(Date, 'now').mockReturnValue(Date.parse('2026-12-23T17:59:50Z'));
    renderProduction();
    await title();
    expect(screen.getByText('Ouvert maintenant')).toBeInTheDocument();
    vi.mocked(Date.now).mockReturnValue(Date.parse('2026-12-23T18:00:20Z'));
    act(() => void vi.advanceTimersByTime(30_000));
    expect(screen.getByText('Fermé maintenant')).toBeInTheDocument();
    vi.useRealTimers();
  });

  it('pas de « réseau lent » avant cinq secondes', () => {
    vi.useFakeTimers();
    server.use(http.get(SHOP, () => new Promise<never>(() => undefined)));
    renderProduction('/shops/7', memoryStorage(), 60_000);
    act(() => void vi.advanceTimersByTime(4900));
    expect(screen.queryByText(/Réseau lent/)).not.toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(200));
    expect(screen.getByText(/Réseau lent/)).toBeInTheDocument();
    vi.useRealTimers();
  });
});

describe('retour', () => {
  it('arrivé par un lien direct, « Retour » mène à l’accueil', async () => {
    const user = userEvent.setup();
    renderApp('/shops/7');
    await title();
    await user.click(screen.getByRole('button', { name: 'Retour' }));
    expect(
      await screen.findByRole('heading', { level: 1, name: /Trouvez les bonnes mains/ }),
    ).toBeInTheDocument();
  });
});

describe('vitrine d’exemple de la maquette', () => {
  const heading = (name: string) => screen.findByRole('heading', { level: 1, name });
  const section = (name: string) => screen.getByRole('region', { name });

  it('la fiche : métier, note, badges, description, quartier, horaires, sans appel à l’API', async () => {
    let calls = 0;
    server.use(http.get(`${API}/api/v1/shops/:id/`, () => (calls++, HttpResponse.json({}))));
    const { container } = renderApp('/shops/demo-aissatou');
    await heading('Aissatou Diallo');
    const main = screen.getByRole('main');
    for (const text of [
      'Couture',
      '4,8/5',
      '32 avis',
      'Numéro vérifié',
      'Pro',
      'Vérifié terrain',
      'Madina, Matam',
      'Lun–Sam · 09:00–18:00',
      'Le numéro est fictif. Les boutons montrent le parcours de contact.',
    ])
      expect(main).toHaveTextContent(text);
    expect(main).toHaveTextContent('Couture sur mesure et retouches');
    expect(document.title).toBe(`Aissatou Diallo – ${BRAND_NAME}`);
    expect(calls).toBe(0);
    // Exemples et pied de page sont chargés à la demande : attendus avant l'analyse.
    await screen.findByText(/Données de démonstration ·/);
    await screen.findByRole('region', { name: 'Avis de démonstration' });
    expect(await axe(container)).toHaveNoViolations();
  });

  it('réalisations, ses annonces et avis ; rien d’un autre métier', async () => {
    renderApp('/shops/demo-aissatou');
    await heading('Aissatou Diallo');
    expect(within(section('Réalisations')).getAllByRole('listitem')).toHaveLength(3);
    expect(section('Réalisations')).toHaveTextContent('Emplacement photo · démonstration · 3');
    const listings = within(section('Ses annonces')).getAllByRole('article');
    expect(listings.map((a) => within(a).getByRole('heading').textContent)).toEqual([
      'Robe sur mesure, tissu au choix',
      'Retouche express en 24 heures',
    ]);
    const reviews = within(section('Avis de démonstration')).getAllByRole('article');
    expect(reviews).toHaveLength(2);
    expect(reviews[0]).toHaveTextContent('Clientèle de démonstration');
    expect(reviews[0]).toHaveTextContent('12 décembre 2026');
    expect(screen.queryByText(/Plat du jour/)).not.toBeInTheDocument();
  });

  it('ses annonces : « Voir la vitrine » ramène à la fiche, sans changer de page', async () => {
    const user = userEvent.setup();
    renderApp('/shops/demo-aissatou');
    await heading('Aissatou Diallo');
    const listings = section('Ses annonces');
    expect(within(listings).getAllByText('Voir la vitrine')).toHaveLength(2);
    document.documentElement.scrollTop = 900;
    await user.click(within(listings).getByRole('link', { name: 'Retouche express en 24 heures' }));
    expect(document.documentElement.scrollTop).toBe(0);
    expect(document.getElementById('contenu')).toHaveFocus();
    expect(screen.getByRole('heading', { level: 1, name: 'Aissatou Diallo' })).toBeInTheDocument();
  });

  it('sans avis, on le dit', async () => {
    renderApp('/shops/demo-mamadou');
    await heading('Mamadou Barry');
    expect(section('Avis de démonstration')).toHaveTextContent('Aucun avis pour le moment.');
  });

  it('« Appeler » ne compose aucun numéro et le dit', async () => {
    const user = userEvent.setup();
    const { container } = renderApp('/shops/demo-aissatou');
    await heading('Aissatou Diallo');
    await user.click(screen.getByRole('button', { name: 'Appeler' }));
    expect(
      screen.getByText('Numéro fictif : aucun appel dans cette version d’essai.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'WhatsApp' })).toBeInTheDocument();
    expect(container.innerHTML).not.toMatch(/tel:|wa\.me/);
  });

  it('artisan d’exemple inconnu : introuvable', async () => {
    renderApp('/shops/demo-personne');
    expect(await heading('Vitrine introuvable')).toBeInTheDocument();
  });

  it('production : une adresse d’exemple est introuvable', async () => {
    renderProduction('/shops/demo-aissatou');
    expect(await heading('Vitrine introuvable')).toBeInTheDocument();
  });
});
