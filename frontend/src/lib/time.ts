/** Heure de Conakry (UTC+0), « 14:32 ». */
const clock = new Intl.DateTimeFormat('fr-GN', {
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Africa/Conakry',
});

export const formatClock = (timestamp: number) => clock.format(timestamp);
