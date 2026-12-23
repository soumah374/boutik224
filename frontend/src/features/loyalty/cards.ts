/**
 * Modèle d'affichage d'une carte de fidélité. Ce n'est pas un type d'API : aucun endpoint de
 * fidélité n'existe encore (voir le handoff FE-009).
 */
export interface CardView {
  id: string;
  shopName: string;
  /** Code de métier, pour le pictogramme. */
  trade: string;
  tradeName?: string;
  quartier?: string;
  stamps: number;
  total: number;
  reward: string;
  /** Date ISO du dernier passage confirmé. */
  lastVisit: string;
  /** Le dernier tampon vient d'être posé : il s'anime. */
  justStamped?: boolean;
  /** Date ISO de fin de validité. */
  validUntil?: string;
  qrValue?: string;
}

export const isComplete = (card: CardView) => card.stamps >= card.total;

/** Récompense à prendre d'abord, puis la plus proche du but, puis la dernière visitée. */
export const sortCards = (cards: CardView[]) =>
  [...cards].sort(
    (a, b) =>
      Number(isComplete(b)) - Number(isComplete(a)) ||
      a.total - a.stamps - (b.total - b.stamps) ||
      b.lastVisit.localeCompare(a.lastVisit),
  );
