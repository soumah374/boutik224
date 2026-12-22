/** Dates affichées en heure de Conakry (UTC+0), en français. */
export function formatDate(iso: string): string {
  return new Intl.DateTimeFormat('fr-GN', {
    dateStyle: 'long',
    timeZone: 'Africa/Conakry',
  }).format(new Date(iso));
}
