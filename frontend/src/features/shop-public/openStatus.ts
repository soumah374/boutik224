import { DAYS, hoursFromApi, type Day } from '../shop/hours';

export type OpenStatus =
  { open: true; until: string } | { open: false; next: { inDays: number; day: Day; time: string } };

/** Jour de la semaine à Conakry (UTC+0, sans heure d'été). */
export const conakryDay = (now: Date): Day => DAYS[(now.getUTCDay() + 6) % 7]!;

/** `undefined` quand aucun horaire n'est renseigné : on n'affirme alors rien. */
export function openStatus(opening: unknown, now: Date): OpenStatus | undefined {
  const hours = hoursFromApi(opening);
  const today = DAYS.indexOf(conakryDay(now));
  const time = now.toISOString().slice(11, 16);
  const current = hours[DAYS[today]!].find((r) => r.start <= time && time < r.end);
  if (current) return { open: true, until: current.end };
  // Jusqu'au même jour de la semaine suivante.
  for (let inDays = 0; inDays <= 7; inDays++) {
    const day = DAYS[(today + inDays) % 7]!;
    const next = hours[day]
      .map((r) => r.start)
      .sort()
      .find((start) => inDays > 0 || start > time);
    if (next) return { open: false, next: { inDays, day, time: next } };
  }
  return undefined;
}
