/**
 * Dernières vitrines consultées, pour les revoir sans réseau. Borné (10 vitrines, 7 jours) et
 * daté. Contient ce que la page publique montre, dont le numéro professionnel public, sauf la
 * position (un atelier est parfois un domicile, et l'itinéraire demande le réseau) ; jamais de
 * jeton, de photo, de clé d'objet ni de donnée sur la personne qui consulte.
 */
import { sanitize, type PublicShop } from './publicShop';

const KEY = 'boutik224.shops';
export const MAX_SHOPS = 10;
export const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
/** Tolérance d'une horloge un peu en avance. */
const CLOCK_SKEW_MS = 24 * 60 * 60 * 1000;

/** Ce que la copie garde d'une vitrine. */
function withoutLocation(shop: PublicShop): PublicShop {
  const kept = { ...shop };
  delete kept.location;
  return kept;
}

interface Entry {
  at: number;
  shop: PublicShop;
}

/** Entrées valides et non périmées, la plus récemment consultée en tête. */
function read(storage: Storage | undefined): Entry[] {
  try {
    const stored: unknown = JSON.parse(storage?.getItem(KEY) ?? '[]');
    if (!Array.isArray(stored)) return [];
    return stored.flatMap((entry: { at?: unknown; shop?: unknown } | null) => {
      const at = entry?.at;
      const shop = sanitize(entry?.shop);
      if (typeof at !== 'number' || !shop) return [];
      const age = Date.now() - at;
      const fresh = age <= MAX_AGE_MS && age >= -CLOCK_SKEW_MS;
      return fresh ? [{ at, shop: withoutLocation(shop) }] : [];
    });
  } catch {
    return [];
  }
}

function write(storage: Storage | undefined, entries: Entry[]): void {
  try {
    if (entries.length === 0) storage?.removeItem(KEY);
    else storage?.setItem(KEY, JSON.stringify(entries.slice(0, MAX_SHOPS)));
  } catch {
    // Stockage plein ou interdit : seule la consultation hors ligne est perdue.
  }
}

export const readShop = (storage: Storage | undefined, id: number) =>
  read(storage).find((entry) => entry.shop.id === id);

const others = (storage: Storage | undefined, id: number) =>
  read(storage).filter((entry) => entry.shop.id !== id);

export function saveShop(storage: Storage | undefined, shop: PublicShop): void {
  write(storage, [{ at: Date.now(), shop: withoutLocation(shop) }, ...others(storage, shop.id)]);
}

export function removeShop(storage: Storage | undefined, id: number): void {
  write(storage, others(storage, id));
}

/**
 * Au démarrage : réécrit la copie telle qu'elle est lue aujourd'hui. Les vitrines périmées sont
 * réellement effacées, et la position disparaît des copies enregistrées par une ancienne version.
 */
export function purgeShops(storage: Storage | undefined): void {
  write(storage, read(storage));
}
