import { DAYS, hoursFromApi, type Day, type HoursForm } from '../shop/hours';

export type OpenStatus =
  /** Sans `until` : ouvert sans interruption toute la semaine. */
  | { open: true; until?: string; untilDay?: Day; untilTomorrow?: boolean }
  | { open: false; next: { inDays: number; day: Day; time: string } };

const DAY = 24 * 60;
const WEEK = 7 * DAY;

/** Minutes depuis lundi 00:00. */
type Interval = [start: number, end: number];

const minutes = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));
const clock = (value: number) =>
  `${String(Math.floor((value % DAY) / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`;
const dayOf = (value: number) => DAYS[Math.floor(value / DAY) % 7]!;

/** Jour de la semaine à Conakry (UTC+0, sans heure d'été). */
export const conakryDay = (now: Date): Day => DAYS[(now.getUTCDay() + 6) % 7]!;

/**
 * Ouvertures réelles de la semaine : les plages qui se touchent n'en font qu'une. Le contrat
 * interdit de franchir minuit : une nuit est saisie « … – 23:59 » puis « 00:00 – … », recollées ici.
 */
function openings(hours: HoursForm): Interval[] {
  const all: Interval[] = DAYS.flatMap((day, index) =>
    hours[day].flatMap(({ start, end }): Interval[] => {
      const overnight =
        end === '23:59' && hours[DAYS[(index + 1) % 7]!].some((r) => r.start === '00:00');
      const from = index * DAY + minutes(start);
      const to = overnight ? (index + 1) * DAY : index * DAY + minutes(end);
      return to > from ? [[from, to]] : [];
    }),
  ).sort((a, b) => a[0] - b[0]);

  const merged: Interval[] = [];
  for (const [from, to] of all) {
    const last = merged.at(-1);
    if (last && from <= last[1]) last[1] = Math.max(last[1], to);
    else merged.push([from, to]);
  }
  // La fin du dimanche touche le début du lundi.
  const first = merged[0];
  const last = merged.at(-1);
  if (first && last && first !== last && first[0] === 0 && last[1] === WEEK) {
    last[1] = WEEK + first[1];
    merged.shift();
  }
  return merged;
}

/** `undefined` quand aucun horaire n'est renseigné : on n'affirme alors rien. */
export function openStatus(opening: unknown, date: Date): OpenStatus | undefined {
  const intervals = openings(hoursFromApi(opening));
  if (intervals.length === 0) return undefined;
  if (intervals[0]![0] === 0 && intervals[0]![1] >= WEEK) return { open: true };

  const today = DAYS.indexOf(conakryDay(date));
  const now = today * DAY + minutes(date.toISOString().slice(11, 16));
  for (const [from, to] of intervals) {
    // Une ouverture commencée le dimanche peut encore courir le lundi.
    const at = [now, now + WEEK].find((t) => from <= t && t < to);
    if (at === undefined) continue;
    const inDays = Math.floor(to / DAY) - Math.floor(at / DAY);
    // Une fermeture dans moins de 24 h se comprend sans nommer le jour.
    if (to - at < DAY) return { open: true, until: clock(to) };
    return {
      open: true,
      until: clock(to),
      ...(inDays === 1 ? { untilTomorrow: true } : { untilDay: dayOf(to) }),
    };
  }
  const next = Math.min(...intervals.map(([from]) => (from > now ? from : from + WEEK)));
  return {
    open: false,
    next: { inDays: Math.floor(next / DAY) - today, day: dayOf(next), time: clock(next % DAY) },
  };
}
