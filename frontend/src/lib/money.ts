const number = new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 0 });

/**
 * `150 000 GNF`. Le code est ajouté à la main (le style « currency » affiche « FG ») et l'espace
 * fine U+202F, absente de nos polices, devient une espace insécable ordinaire.
 */
export function formatGnf(amount: number): string {
  return `${number.format(amount).replace(/\u202f/g, '\u00a0')}\u00a0GNF`;
}
