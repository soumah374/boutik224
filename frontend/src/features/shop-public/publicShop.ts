/**
 * La vitrine telle que l'écran public la montre. Tout ce qui devient un lien est validé ici, que
 * la valeur vienne de l'API ou de la copie gardée sur le téléphone.
 */
import { DAYS, hoursFromApi, hoursToApi, MAX_RANGES_PER_DAY, type HoursApi } from '../shop/hours';
import { parseThumbnails, type Thumbnails } from './thumbnails';

export interface ShopPicture extends Thumbnails {
  id: number;
}

export interface PublicShop {
  id: number;
  name?: string;
  /** Texte brut sur plusieurs lignes. */
  description?: string;
  /** Codes du référentiel des métiers. */
  trades: string[];
  /** Libellés donnés par la vitrine, désactivés compris ; absents des copies plus anciennes. */
  tradeDetails?: { code: string; name: string }[];
  quartier?: string;
  commune?: string;
  location?: { lat: number; lng: number };
  hours: HoursApi;
  /** Numéro professionnel public, au format `+224XXXXXXXXX`. */
  phone?: string;
  whatsapp?: string;
  /** Photos de présentation, la couverture en tête ; jamais dans la copie du téléphone. */
  photos?: ShopPicture[];
  /** Leur nombre, seul gardé dans la copie : leur place est prise avant la réponse. */
  photoCount?: number;
}

/** Borne du contrat. */
const MAX_PHOTOS = 10;
const PHONE = /^\+224\d{9}$/;
/** Seul hôte accepté : le lien `wa.me` que construit le serveur, sans paramètre. */
const WHATSAPP = /^https:\/\/wa\.me\/[1-9]\d{7,14}$/;
const CODE = /^[-a-zA-Z0-9_]{1,60}$/;

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

/** Texte borné, compté en caractères entiers pour ne pas couper un émoji. */
const text = (value: unknown, max = 100) =>
  typeof value === 'string' && value.trim()
    ? Array.from(value.trim()).slice(0, max).join('')
    : undefined;

const matching = (value: unknown, pattern: RegExp) =>
  typeof value === 'string' && pattern.test(value) ? value : undefined;

/** Bornes de la Guinée, celles du contrat. */
const within = (value: unknown, min: number, max: number): value is number =>
  typeof value === 'number' && value >= min && value <= max;

function position(value: unknown) {
  if (!isObject(value)) return undefined;
  const { lat, lng } = value;
  return within(lat, 7, 12.8) && within(lng, -15.2, -7.5) ? { lat, lng } : undefined;
}

/** Horaires lus avec la borne du contrat : quelques plages par jour, pas une liste sans fin. */
function boundedHours(value: unknown): HoursApi {
  const hours = hoursFromApi(value);
  for (const day of DAYS) hours[day] = hours[day].slice(0, MAX_RANGES_PER_DAY);
  return hoursToApi(hours);
}

function namedTrades(value: unknown) {
  const items = (Array.isArray(value) ? value : []).flatMap((item: unknown) => {
    if (!isObject(item)) return [];
    const code = matching(item.code, CODE);
    const name = text(item.name);
    return code && name ? [{ code, name }] : [];
  });
  return items.length > 0 ? items.slice(0, 10) : undefined;
}

export function sanitize(raw: unknown): PublicShop | undefined {
  if (!isObject(raw) || !Number.isSafeInteger(raw.id)) return undefined;
  const optional = {
    name: text(raw.name),
    description: text(raw.description, 500),
    quartier: text(raw.quartier),
    commune: text(raw.commune),
    location: position(raw.location),
    phone: matching(raw.phone, PHONE),
    whatsapp: matching(raw.whatsapp, WHATSAPP),
    tradeDetails: namedTrades(raw.tradeDetails),
    photoCount: within(raw.photoCount, 0, MAX_PHOTOS) ? Math.floor(raw.photoCount) : undefined,
  };
  return {
    ...(Object.fromEntries(
      Object.entries(optional).filter(([, value]) => value !== undefined),
    ) as typeof optional),
    id: raw.id as number,
    trades: (Array.isArray(raw.trades) ? raw.trades : [])
      .filter((code): code is string => matching(code, CODE) !== undefined)
      .slice(0, 10),
    hours: boundedHours(raw.hours),
  };
}

function pictures(value: unknown): ShopPicture[] {
  return (Array.isArray(value) ? value : [])
    .flatMap((item: unknown) => {
      if (!isObject(item) || !Number.isSafeInteger(item.id)) return [];
      const images = parseThumbnails(item.images);
      return images ? [{ id: item.id as number, ...images }] : [];
    })
    .slice(0, MAX_PHOTOS);
}

/** Réponse de `GET /shops/{shop_id}/`. */
export function parseShop(body: unknown): PublicShop | undefined {
  if (!isObject(body) || !Array.isArray(body.trades)) return undefined;
  const name = (value: unknown) => (isObject(value) ? value.name : undefined);
  const shop = sanitize({
    id: body.id,
    name: body.name,
    description: body.description,
    trades: body.trades,
    tradeDetails: body.trade_details,
    quartier: name(body.quartier),
    commune: name(body.commune),
    location: body.location,
    hours: body.opening_hours,
    phone: body.phone,
    whatsapp: body.whatsapp_url,
  });
  // Hors de `sanitize`, qui relit aussi la copie du téléphone : elle ne porte aucune photo.
  if (!shop) return undefined;
  const photos = pictures(body.photos);
  return { ...shop, photos, photoCount: photos.length };
}

/** Identifiant tiré de l'adresse : un entier positif, sinon aucun appel. */
export const parseShopId = (value: string | undefined) =>
  value && /^[1-9]\d{0,14}$/.test(value) ? Number(value) : undefined;

export const directionsUrl = ({ lat, lng }: { lat: number; lng: number }) =>
  `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(`${lat},${lng}`)}`;
