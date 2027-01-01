import { exampleShop } from '../../test/shopMocks';
import { memoryStorage } from '../../test/render';
import { parseShop } from './publicShop';
import { purgeShops, readShop, removeShop, saveShop } from './shopCache';

const parsed = (patch: object = {}) => parseShop({ ...exampleShop, ...patch })!;

describe('valeurs reçues', () => {
  it.each([
    'https://evil.example/224622123456',
    'https://wa.me.evil.example/224622123456',
    'https://wa.me@evil.example/1',
    'http://wa.me/224622123456',
    'https://wa.me/224622123456?text=x',
    'javascript:alert(1)',
    '',
    null,
  ])('lien WhatsApp refusé : %j', (whatsapp_url) => {
    expect(parsed({ whatsapp_url }).whatsapp).toBeUndefined();
  });

  it.each([
    'javascript:alert(1)',
    '+224622123456;ext=1',
    '+224622123456,123#',
    '*144#',
    '+33612345678',
    '',
  ])('téléphone refusé : %j', (phone) => {
    expect(parsed({ phone }).phone).toBeUndefined();
  });

  it.each([
    { lat: 48.85, lng: 2.35 },
    { lat: '9.5', lng: -13.7 },
    { lat: Number.NaN, lng: -13.7 },
    null,
  ])('position hors contrat ignorée : %j', (location) => {
    expect(parsed({ location }).location).toBeUndefined();
  });

  it.each([
    { lat: 9.5, lng: -15.3 },
    { lat: 9.5, lng: -7.4 },
    { lat: 6.9, lng: -13.7 },
    { lat: 12.9, lng: -13.7 },
  ])('position hors de la Guinée : %j', (location) => {
    expect(parsed({ location }).location).toBeUndefined();
  });

  it('listes et textes bornés : 10 métiers, 100 caractères, 3 plages par jour', () => {
    const shop = parsed({
      name: 'a'.repeat(150),
      trades: Array.from({ length: 14 }, (_, i) => `m${i}`),
      opening_hours: {
        mon: Array.from({ length: 40 }, (_, i) => [`0${i % 9}:00`, `0${i % 9}:30`]),
      },
    });
    expect(shop.name).toHaveLength(100);
    expect(shop.trades).toHaveLength(10);
    expect(shop.hours.mon).toHaveLength(3);
  });

  it('description : lignes gardées, 500 caractères au plus, sans couper un émoji', () => {
    expect(parsed({ description: ' Robes\n\nRetouches ' }).description).toBe('Robes\n\nRetouches');
    expect(parsed({ description: '🧵'.repeat(600) }).description).toBe('🧵'.repeat(500));
    for (const description of ['', '  ', null, undefined, 12, ['a']])
      expect(parsed({ description }).description).toBeUndefined();
  });

  it.each([null, 'texte', {}, { id: '7' }])('réponse inexploitable : %j', (body) => {
    expect(parseShop(body)).toBeUndefined();
  });

  it('ne garde que ce que l’écran montre : ni clé de photo, ni statut, ni champ en plus', () => {
    const kept = JSON.stringify(parsed({ owner: { phone: '+224600000000' } }));
    expect(kept).not.toMatch(/facade|"key"|owner|status|600000000/);
  });
});

describe('copie hors ligne', () => {
  const day = 24 * 60 * 60 * 1000;
  const now = Date.parse('2026-12-23T10:00:00Z');
  beforeEach(() => vi.spyOn(Date, 'now').mockReturnValue(now));
  afterEach(() => vi.restoreAllMocks());

  it('datée, relue, puis retirée', () => {
    const storage = memoryStorage();
    saveShop(storage, parsed());
    const kept = parsed();
    delete kept.location;
    delete kept.photos;
    expect(readShop(storage, 7)).toEqual({ at: now, shop: kept });
    removeShop(storage, 7);
    expect(readShop(storage, 7)).toBeUndefined();
    expect(storage.length).toBe(0);
  });

  it('la description est relue hors ligne, retours à la ligne compris', () => {
    const storage = memoryStorage();
    saveShop(storage, parsed({ description: 'Robes\n\nRetouches' }));
    expect(readShop(storage, 7)?.shop.description).toBe('Robes\n\nRetouches');
  });

  it('la position n’est jamais enregistrée', () => {
    const storage = memoryStorage();
    saveShop(storage, parsed());
    expect(storage.getItem('boutik224.shops')).not.toMatch(/location|9\.5092|13\.7122/);
  });

  it('purge : efface les copies périmées et la position des copies déjà enregistrées', () => {
    const entry = (id: number, at: number) => ({ at, shop: parsed({ id }) });
    const storage = memoryStorage({
      'boutik224.shops': JSON.stringify([entry(1, now - day), entry(2, now - 68 * day)]),
    });
    purgeShops(storage);
    const stored = storage.getItem('boutik224.shops')!;
    expect(JSON.parse(stored)).toHaveLength(1);
    expect(stored).toContain('"id":1');
    expect(stored).not.toMatch(/location|9\.5092|"id":2/);
    vi.mocked(Date.now).mockReturnValue(now + 7 * day);
    purgeShops(storage);
    expect(storage.length).toBe(0);
  });

  it('purge sans stockage, ou contenu illisible : aucune erreur, rien de gardé', () => {
    expect(() => purgeShops(undefined)).not.toThrow();
    const storage = memoryStorage({ 'boutik224.shops': 'pas du JSON' });
    purgeShops(storage);
    expect(storage.length).toBe(0);
  });

  it('dix vitrines au plus : la plus ancienne consultation part', () => {
    const storage = memoryStorage();
    for (let id = 1; id <= 11; id++) saveShop(storage, parsed({ id }));
    saveShop(storage, parsed({ id: 2 }));
    saveShop(storage, parsed({ id: 12 }));
    expect(readShop(storage, 1)).toBeUndefined();
    expect(readShop(storage, 3)).toBeUndefined();
    expect(readShop(storage, 2)).toBeDefined();
    expect(readShop(storage, 12)).toBeDefined();
    expect(storage.length).toBe(1);
  });

  it('plus de sept jours, ou datée du futur : oubliée', () => {
    const storage = memoryStorage();
    saveShop(storage, parsed());
    vi.mocked(Date.now).mockReturnValue(now + 7 * day + 1);
    expect(readShop(storage, 7)).toBeUndefined();
    vi.mocked(Date.now).mockReturnValue(now - 2 * day);
    expect(readShop(storage, 7)).toBeUndefined();
  });

  it.each(['pas du JSON', '{}', '[null]', '[{"at":"x","shop":{"id":7}}]'])(
    'contenu illisible : %s',
    (content) => {
      const storage = memoryStorage({ 'boutik224.shops': content });
      expect(readShop(storage, 7)).toBeUndefined();
      saveShop(storage, parsed());
      expect(readShop(storage, 7)).toBeDefined();
    },
  );

  it('un contenu modifié à la main est revalidé', () => {
    const storage = memoryStorage({
      'boutik224.shops': JSON.stringify([
        { at: now, shop: { ...parsed(), whatsapp: 'javascript:alert(1)', phone: '*144#' } },
      ]),
    });
    expect(readShop(storage, 7)?.shop).not.toHaveProperty('phone');
    expect(readShop(storage, 7)?.shop).not.toHaveProperty('whatsapp');
  });

  it('stockage interdit : aucune erreur', () => {
    const storage = {
      ...memoryStorage(),
      setItem: () => {
        throw new Error('quota');
      },
    };
    expect(() => saveShop(storage, parsed())).not.toThrow();
    expect(() => saveShop(undefined, parsed())).not.toThrow();
  });
});
