/** Cartes fictives de la maquette : boutiques, lieux, récompenses et dates d'exemple. */
import type { CardView } from '../features/loyalty/cards';

const INITIAL: CardView[] = [
  {
    id: 'demo-aissatou',
    shopName: 'Atelier Aissatou',
    trade: 'couture',
    tradeName: 'Couture',
    quartier: 'Madina',
    stamps: 7,
    total: 10,
    reward: 'Une retouche simple offerte',
    lastVisit: '2026-12-18T11:00:00Z',
    validUntil: '2027-06-30T12:00:00Z',
    qrValue: 'boutik224:demo:carte-aissatou',
  },
  {
    id: 'demo-mariam',
    shopName: 'Salon Mariam',
    trade: 'coiffure',
    tradeName: 'Coiffure',
    quartier: 'Taouyah',
    stamps: 3,
    total: 8,
    reward: 'Un soin capillaire offert',
    lastVisit: '2026-12-10T09:00:00Z',
    validUntil: '2027-05-31T12:00:00Z',
    qrValue: 'boutik224:demo:carte-mariam',
  },
];

/** En mémoire seulement : recharger la page rend les cartes à leur état de départ. */
let cards = INITIAL;

export const demoCards = () => Promise.resolve(cards);

export function addDemoStamp(id: string) {
  cards = cards.map((card) =>
    card.id === id && card.stamps < card.total
      ? { ...card, stamps: card.stamps + 1, justStamped: true }
      : card,
  );
}

export const resetDemoCards = () => {
  cards = INITIAL;
};
