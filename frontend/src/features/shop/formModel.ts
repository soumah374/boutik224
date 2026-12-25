/** Valeurs du formulaire de vitrine : schéma, conversions vers/depuis l'API, différences. */
import { z } from 'zod';
import type { TFunction } from 'i18next';
import { ApiError } from '../../api/errors';
import { nationalPhone } from '../../lib/phone';
import {
  DAYS,
  emptyHours,
  hoursFromApi,
  hoursToApi,
  validateHours,
  type Day,
  type HoursApi,
  type HoursForm,
} from './hours';
import type { Shop, ShopPatch, ShopWrite } from './shopApi';

/** Bornes de la Guinée, reprises de openapi/schema.yml (`location.lat` / `location.lng`). */
export const GUINEA_BOUNDS = { lat: [7.0, 12.8], lng: [-15.2, -7.5] } as const;
export const MAX_TRADES = 5;
export const MAX_NAME_LENGTH = 100;
export const MAX_DESCRIPTION_LENGTH = 500;

/** Caractères en trop, comptés comme le serveur : un émoji simple en vaut un. */
const excess = (text: string) => Array.from(text.trim()).length - MAX_DESCRIPTION_LENGTH;

export interface ShopFormValues {
  name: string;
  description: string;
  trades: string[];
  commune: string;
  quartier: string;
  lat: string;
  lng: string;
  hours: HoursForm;
  phone: string;
  whatsapp: string;
}

export type FieldName = keyof ShopFormValues;

export function emptyValues(): ShopFormValues {
  return {
    name: '',
    description: '',
    trades: [],
    commune: '',
    quartier: '',
    lat: '',
    lng: '',
    hours: emptyHours(),
    phone: '',
    whatsapp: '',
  };
}

/** Le serveur ne renvoie que `whatsapp_url` (https://wa.me/224…) : on retrouve le numéro national. */
function whatsappFromUrl(url: string | null | undefined): string {
  const digits = /^https:\/\/wa\.me\/(\d+)$/.exec(url ?? '')?.[1];
  return digits ? nationalPhone(`+${digits}`) : '';
}

export function valuesFromShop(shop: Shop): ShopFormValues {
  return {
    name: shop.name ?? '',
    description: shop.description ?? '',
    trades: [...shop.trades],
    commune: shop.commune?.code ?? '',
    quartier: shop.quartier?.code ?? '',
    lat: shop.location ? String(shop.location.lat) : '',
    lng: shop.location ? String(shop.location.lng) : '',
    hours: hoursFromApi(shop.opening_hours),
    phone: nationalPhone(shop.phone ?? ''),
    whatsapp: whatsappFromUrl(shop.whatsapp_url),
  };
}

/** Nombre saisi (virgule décimale acceptée) ; `undefined` si vide, `NaN` si illisible. */
export function parseCoordinate(text: string | undefined): number | undefined {
  const clean = (text ?? '').trim().replace(',', '.');
  if (clean === '') return undefined;
  return /^-?\d+(\.\d+)?$/.test(clean) ? Number(clean) : Number.NaN;
}

export function buildSchema(t: TFunction) {
  const coordinate = (
    value: string,
    other: string,
    [min, max]: readonly [number, number],
    key: 'lat' | 'lng',
    path: FieldName,
    ctx: z.RefinementCtx,
  ) => {
    const n = parseCoordinate(value);
    if (n === undefined) {
      if (parseCoordinate(other) !== undefined) {
        ctx.addIssue({ code: 'custom', path: [path], message: t(`shop.form.${key}.both`) });
      }
    } else if (Number.isNaN(n)) {
      ctx.addIssue({ code: 'custom', path: [path], message: t(`shop.form.${key}.number`) });
    } else if (n < min || n > max) {
      ctx.addIssue({ code: 'custom', path: [path], message: t(`shop.form.${key}.range`) });
    }
  };
  return z
    .object({
      name: z
        .string()
        .trim()
        .min(1, t('shop.form.name.required'))
        .max(MAX_NAME_LENGTH, t('shop.form.name.tooLong')),
      description: z.string(),
      trades: z.array(z.string()).max(MAX_TRADES, t('shop.form.trades.tooMany')),
      commune: z.string(),
      quartier: z.string(),
      lat: z.string(),
      lng: z.string(),
      hours: z.custom<HoursForm>(),
      phone: z.string(),
      whatsapp: z.string(),
    })
    .superRefine((v, ctx) => {
      coordinate(v.lat, v.lng, GUINEA_BOUNDS.lat, 'lat', 'lat', ctx);
      coordinate(v.lng, v.lat, GUINEA_BOUNDS.lng, 'lng', 'lng', ctx);
      const tooMany = excess(v.description);
      if (tooMany > 0) {
        ctx.addIssue({
          code: 'custom',
          path: ['description'],
          message: t('shop.form.description.tooLong', {
            max: MAX_DESCRIPTION_LENGTH,
            excess: tooMany,
          }),
        });
      }
      const problem = validateHours(v.hours);
      if (problem) {
        ctx.addIssue({
          code: 'custom',
          path: ['hours'],
          message: t(`shop.form.hours.errors.${problem.reason}`, {
            day: t(`shop.days.${problem.day}`),
          }),
        });
      }
    });
}

/** Contenu complet de la vitrine, tel que l'API l'attend (`null` = vide). */
interface FullPayload {
  name: string;
  /** Vide : chaîne vide, l'API refuse `null`. */
  description: string;
  trades: string[];
  quartier: string | null;
  location: { lat: number; lng: number } | null;
  opening_hours: HoursApi;
  phone: string | null;
  whatsapp: string | null;
}

function nonEmpty(text: string | undefined): string | null {
  const clean = (text ?? '').trim();
  return clean === '' ? null : clean;
}

function toFullPayload(v: ShopFormValues): FullPayload {
  const lat = parseCoordinate(v.lat);
  const lng = parseCoordinate(v.lng);
  return {
    name: v.name.trim(),
    description: v.description.trim(),
    trades: v.trades,
    quartier: nonEmpty(v.quartier),
    location: lat !== undefined && lng !== undefined ? { lat, lng } : null,
    opening_hours: hoursToApi(v.hours),
    phone: nonEmpty(v.phone),
    whatsapp: nonEmpty(v.whatsapp),
  };
}

/** Création : on n'envoie que ce qui est renseigné. */
export function createPayload(values: ShopFormValues): ShopWrite {
  const full = toFullPayload(values);
  return {
    name: full.name,
    ...(full.description && { description: full.description }),
    ...(full.trades.length > 0 && { trades: full.trades }),
    ...(full.quartier && { quartier: full.quartier }),
    ...(full.location && { location: full.location }),
    ...(Object.keys(full.opening_hours).length > 0 && { opening_hours: full.opening_hours }),
    ...(full.phone && { phone: full.phone }),
    ...(full.whatsapp && { whatsapp: full.whatsapp }),
  };
}

const sameValue = (key: keyof FullPayload, a: FullPayload, b: FullPayload) =>
  key === 'trades'
    ? JSON.stringify([...a.trades].sort()) === JSON.stringify([...b.trades].sort())
    : JSON.stringify(a[key]) === JSON.stringify(b[key]);

/** Modification : uniquement les champs différents de la vitrine d'origine. */
export function patchPayload(initial: ShopFormValues, current: ShopFormValues): ShopPatch {
  const before = toFullPayload(initial);
  const after = toFullPayload(current);
  const patch: Record<string, unknown> = {};
  for (const key of Object.keys(after) as (keyof FullPayload)[]) {
    if (!sameValue(key, before, after)) patch[key] = after[key];
  }
  return patch as ShopPatch;
}

/** Premier message texte trouvé dans une valeur d'erreur (chaîne, liste ou objet imbriqué). */
function firstMessage(value: unknown): string | undefined {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(firstMessage).find(Boolean);
  if (typeof value === 'object' && value !== null) {
    return Object.values(value).map(firstMessage).find(Boolean);
  }
  return undefined;
}

export interface SubmitProblem {
  fields: Partial<Record<FieldName, string>>;
  hoursDay?: Day;
  /** Message général, pour tout ce qui n'est pas rattaché à un champ. */
  banner?: string;
}

const API_FIELDS = ['name', 'description', 'trades', 'quartier', 'phone', 'whatsapp'] as const;

function validationProblem(details: Record<string, unknown>, fallback: string): SubmitProblem {
  const fields: SubmitProblem['fields'] = {};
  const problem: SubmitProblem = { fields };
  for (const key of API_FIELDS) {
    const message = firstMessage(details[key]);
    if (message) fields[key] = message;
  }
  const location = details.location;
  const latMessage = firstMessage((location as { lat?: unknown } | undefined)?.lat);
  const lngMessage = firstMessage((location as { lng?: unknown } | undefined)?.lng);
  const whole =
    typeof location === 'string' || Array.isArray(location) ? firstMessage(location) : '';
  if (latMessage ?? whole) fields.lat = latMessage ?? whole;
  if (lngMessage) fields.lng = lngMessage;
  const hours = details.opening_hours;
  const hoursMessage = firstMessage(hours);
  if (hoursMessage) {
    fields.hours = hoursMessage;
    const day = typeof hours === 'object' && hours ? Object.keys(hours)[0] : undefined;
    if (day && (DAYS as readonly string[]).includes(day)) problem.hoursDay = day as Day;
  }
  if (Object.keys(fields).length === 0) problem.banner = fallback;
  return problem;
}

/** Traduit une erreur d'envoi (création ou modification) en messages de champ ou général. */
export function describeSubmitError(
  error: unknown,
  t: TFunction,
  fallback: (error: unknown) => string,
): SubmitProblem {
  if (!(error instanceof ApiError)) return { fields: {}, banner: fallback(error) };
  if (error.code === 'validation_error') {
    return validationProblem(error.details, fallback(error));
  }
  if (error.code === 'shop_incomplete') {
    const missing = Array.isArray(error.details.missing) ? error.details.missing : [];
    const labels = missing.map((item) =>
      t(`shop.form.missing.${String(item)}`, { defaultValue: String(item) }),
    );
    return { fields: {}, banner: t('shop.form.incomplete', { missing: labels.join(', ') }) };
  }
  if (error.code === 'invalid_transition') {
    return { fields: {}, banner: t('shop.form.closed') };
  }
  return { fields: {}, banner: fallback(error) };
}
