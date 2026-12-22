/** Horaires d'ouverture : conversion entre le format de l'API et celui du formulaire. */

export const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'] as const;
export type Day = (typeof DAYS)[number];
export const MAX_RANGES_PER_DAY = 3;

export interface TimeRange {
  start: string;
  end: string;
}
export type HoursForm = Record<Day, TimeRange[]>;
export type HoursApi = Partial<Record<Day, [string, string][]>>;

const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;

export function emptyHours(): HoursForm {
  return { mon: [], tue: [], wed: [], thu: [], fri: [], sat: [], sun: [] };
}

function isRange(value: unknown): value is [string, string] {
  return (
    Array.isArray(value) &&
    value.length === 2 &&
    typeof value[0] === 'string' &&
    typeof value[1] === 'string' &&
    TIME.test(value[0]) &&
    TIME.test(value[1])
  );
}

/** Lecture tolérante : l'API type `opening_hours` librement, on ignore ce qui est inattendu. */
export function hoursFromApi(value: unknown): HoursForm {
  const result = emptyHours();
  if (typeof value !== 'object' || value === null) return result;
  for (const day of DAYS) {
    const ranges = (value as Record<string, unknown>)[day];
    if (Array.isArray(ranges)) {
      result[day] = ranges.filter(isRange).map(([start, end]) => ({ start, end }));
    }
  }
  return result;
}

/** Jours sans plage omis (« absent = fermé »). */
export function hoursToApi(form: HoursForm): HoursApi {
  const result: HoursApi = {};
  for (const day of DAYS) {
    if (form[day].length > 0) result[day] = form[day].map((r) => [r.start, r.end]);
  }
  return result;
}

export function hoursEqual(a: HoursForm, b: HoursForm): boolean {
  return JSON.stringify(hoursToApi(a)) === JSON.stringify(hoursToApi(b));
}

export type HoursProblem = 'incomplete' | 'order' | 'overlap' | 'tooMany';

/** Première anomalie, dans l'ordre de la semaine ; `null` si tout est valide. */
export function validateHours(form: HoursForm): { day: Day; reason: HoursProblem } | null {
  for (const day of DAYS) {
    const ranges = form[day];
    if (ranges.length > MAX_RANGES_PER_DAY) return { day, reason: 'tooMany' };
    if (ranges.some((r) => !TIME.test(r.start) || !TIME.test(r.end))) {
      return { day, reason: 'incomplete' };
    }
    if (ranges.some((r) => r.start >= r.end)) return { day, reason: 'order' };
    for (let i = 1; i < ranges.length; i++) {
      const previous = ranges[i - 1];
      const current = ranges[i];
      if (previous && current && current.start < previous.end) return { day, reason: 'overlap' };
    }
  }
  return null;
}
