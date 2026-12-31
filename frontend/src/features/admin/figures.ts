/** Mise en forme et évolution des indicateurs. */
const count = new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 2 });
const rate = new Intl.NumberFormat('fr-GN', { style: 'percent', maximumFractionDigits: 1 });
// Jours UTC (Conakry), quel que soit le fuseau de l'appareil.
const day = new Intl.DateTimeFormat('fr-GN', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});

/** L'espace fine U+202F est absente de nos polices (voir `formatGnf`). */
const spaced = (text: string) => text.replace(/\u202f/g, '\u00a0');

export const formatCount = (value: number) => spaced(count.format(value));
/** `value` est une proportion de 0 à 1. */
export const formatRate = (value: number) => spaced(rate.format(value));
export const formatDay = (date: string) => day.format(new Date(`${date}T00:00:00Z`));

export interface Change {
  direction: 'up' | 'down' | 'same';
  /** `null` : pas de pourcentage honnête à donner. */
  percent: number | null;
}

/** `null` : une des deux valeurs est inconnue, il n'y a rien à comparer. */
export function changeBetween(current: number | null, previous: number | null): Change | null {
  if (current === null || previous === null) return null;
  if (current === previous) return { direction: 'same', percent: null };
  return {
    direction: current > previous ? 'up' : 'down',
    // Parti de zéro ou d'un nombre négatif, ou passé sous zéro : un pourcentage tromperait.
    percent: previous > 0 && current >= 0 ? ((current - previous) / previous) * 100 : null,
  };
}
