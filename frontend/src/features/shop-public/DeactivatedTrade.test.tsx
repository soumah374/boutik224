/** Un métier désactivé reste affiché sur les vitrines qui l'ont (BE-062-a). */
import { act, screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import { parseShop } from './publicShop';
import { readShop, saveShop } from './shopCache';

const SHOP = `${API}/api/v1/shops/7/`;
/** « Broderie » n'est plus dans `/ref/trades/`. */
const shop = {
  ...exampleShop,
  status: 'active',
  trades: ['couture', 'broderie'],
  trade_details: [
    { code: 'couture', name: 'Couture et stylisme', is_active: true },
    { code: 'broderie', name: 'Broderie', is_active: false },
  ],
};
const olderShop: Partial<typeof shop> = { ...shop };
delete olderShop.trade_details;

const serve = (body: object = shop) => server.use(http.get(SHOP, () => HttpResponse.json(body)));
const trades = async () => {
  const list = await screen.findByRole('list', { name: 'Métiers' });
  return () =>
    within(list)
      .getAllByRole('listitem')
      .map((item) => item.textContent);
};

beforeEach(() => server.use(...referentialHandlers));
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

describe('vitrine publique', () => {
  it('nomme le métier désactivé, sans mention pour le visiteur', async () => {
    serve();
    renderApp('/shops/7');
    const list = await trades();
    await vi.waitFor(() => expect(list()).toEqual(['Couture et stylisme', 'Broderie']));
    expect(screen.queryByText(/désactivé/i)).not.toBeInTheDocument();
  });

  it('montre les libellés reçus sans attendre le référentiel', async () => {
    serve();
    server.use(
      http.get(`${API}/api/v1/ref/trades/`, () =>
        HttpResponse.json(apiError('server_error', 'x'), { status: 500 }),
      ),
    );
    renderApp('/shops/7');
    const list = await trades();
    expect(list()).toEqual(['Couture et stylisme', 'Broderie']);
  });

  it('hors ligne : la copie du téléphone garde les libellés', async () => {
    serve();
    const storage = memoryStorage();
    const first = renderApp('/shops/7', { storage });
    await screen.findByText('Broderie');
    first.unmount();
    // Sans la copie du référentiel : seuls les libellés de la vitrine restent.
    storage.removeItem('boutik224.ref.trades');
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    server.use(http.get(SHOP, () => HttpResponse.error()));
    renderApp('/shops/7', { storage });
    const list = await trades();
    expect(list()).toEqual(['Couture et stylisme', 'Broderie']);
  });

  it('API sans `trade_details` : les noms viennent du référentiel, comme avant', async () => {
    serve(olderShop);
    renderApp('/shops/7');
    const list = await trades();
    expect(list()).toEqual(['Couture et stylisme']);
  });
});

describe('ma vitrine', () => {
  it('le propriétaire voit le nom du métier désactivé, pas son code', async () => {
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(shop)),
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)),
    );
    renderApp('/vitrine', { withSession: true });
    const list = await trades();
    await vi.waitFor(() => expect(list()).toEqual(['Couture et stylisme', 'Broderie']));
  });
});

describe('libellés reçus et copie gardée', () => {
  it('ne garde que des entrées valides, bornées, sans champ en plus', () => {
    const parsed = parseShop({
      ...shop,
      trade_details: [
        null,
        'broderie',
        { code: 'pas un code', name: 'x' },
        { code: 'vide', name: '  ' },
        { code: 'long', name: 'a'.repeat(150), is_active: false, owner: 'secret' },
        ...Array.from({ length: 14 }, (_, i) => ({ code: `m${i}`, name: `M${i}` })),
      ],
    })!;
    expect(parsed.tradeDetails).toHaveLength(10);
    expect(parsed.tradeDetails![0]).toEqual({ code: 'long', name: 'a'.repeat(100) });
  });

  it.each([undefined, null, 'x', {}])('`trade_details` = %j : les codes restent', (details) => {
    const parsed = parseShop({ ...shop, trade_details: details })!;
    expect(parsed.trades).toEqual(['couture', 'broderie']);
    expect(parsed).not.toHaveProperty('tradeDetails');
  });

  it('la copie rend les libellés tels quels', () => {
    const storage = memoryStorage();
    saveShop(storage, parseShop(shop)!);
    expect(readShop(storage, 7)!.shop.tradeDetails).toEqual([
      { code: 'couture', name: 'Couture et stylisme' },
      { code: 'broderie', name: 'Broderie' },
    ]);
  });

  it('une copie écrite par la version précédente reste lisible', () => {
    const old = { id: 7, trades: ['couture'], hours: {} };
    const storage = memoryStorage({
      'boutik224.shops': JSON.stringify([{ at: Date.now(), shop: old }]),
    });
    expect(readShop(storage, 7)!.shop).toMatchObject({ trades: ['couture'] });
    expect(readShop(storage, 7)!.shop).not.toHaveProperty('tradeDetails');
  });
});
