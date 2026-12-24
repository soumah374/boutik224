import { sortCards, type CardView } from './cards';

const card = (id: string, patch: Partial<CardView> = {}): CardView => ({
  id,
  shopName: id,
  trade: 'coiffure',
  stamps: 1,
  total: 10,
  reward: 'Une coiffure offerte',
  lastVisit: '2026-12-01T10:00:00Z',
  ...patch,
});

it('récompense disponible d’abord, puis la plus proche du but, puis la plus récente', () => {
  const cards = [
    card('loin'),
    card('proche', { stamps: 4, total: 5 }),
    card('pleine', { stamps: 12, total: 12 }),
    card('loin-recente', { lastVisit: '2026-12-20T10:00:00Z' }),
  ];
  const before = cards.map((c) => c.id);
  expect(sortCards(cards).map((c) => c.id)).toEqual(['pleine', 'proche', 'loin-recente', 'loin']);
  expect(cards.map((c) => c.id)).toEqual(before);
});
