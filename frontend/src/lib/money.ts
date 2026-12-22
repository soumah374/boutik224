const number = new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 0 });

/**
 * `150 000 GNF`. Le code est ajouté à la main (le style « currency » affiche « FG ») et l'espace
 * fine U+202F, absente de nos polices, devient une espace insécable ordinaire.
 * Une valeur non finie (donnée manquante ou calcul raté) s'affiche comme un tiret.
 */
export function formatGnf(amount: number): string {
  if (!Number.isFinite(amount)) return '—';
  // Évite « -0 » pour les valeurs qui s'arrondissent à zéro.
  const value = Math.abs(amount) < 0.5 ? 0 : amount;
  return `${number.format(value).replace(/\u202f/g, '\u00a0')}\u00a0GNF`;
}
