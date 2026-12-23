/**
 * Dernière copie des référentiels, pour les consulter hors ligne. Données publiques seulement :
 * aucun jeton, aucune donnée personnelle, aucune position.
 */
import type { components } from '../../api/generated/schema';

type Commune = components['schemas']['Commune'];
type Trade = components['schemas']['Trade'];

const PREFIX = 'boutik224.ref.';

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;
const isNamed = (value: unknown): value is Record<string, unknown> =>
  isObject(value) && typeof value.code === 'string' && typeof value.name === 'string';
const isPlace = (value: unknown) =>
  isNamed(value) &&
  (value.centroid === null ||
    (isObject(value.centroid) &&
      typeof value.centroid.lat === 'number' &&
      typeof value.centroid.lng === 'number'));

export const isTrade = (value: unknown): value is Trade => isNamed(value);
export const isCommune = (value: unknown): value is Commune =>
  isPlace(value) &&
  Array.isArray((value as Record<string, unknown>).quartiers) &&
  ((value as Record<string, unknown>).quartiers as unknown[]).every(isPlace);

export function readRefs<T>(
  storage: Storage | undefined,
  name: string,
  isItem: (value: unknown) => value is T,
): { at: number; data: T[] } | undefined {
  try {
    const stored: unknown = JSON.parse(storage?.getItem(PREFIX + name) ?? 'null');
    if (!isObject(stored) || typeof stored.at !== 'number') return undefined;
    const { at, data } = stored;
    if (!Array.isArray(data) || !data.every(isItem)) return undefined;
    // Datée du futur (horloge du téléphone corrigée depuis) : à redemander, pas fraîche.
    return { at: at > Date.now() ? 0 : at, data };
  } catch {
    return undefined;
  }
}

export function writeRefs(storage: Storage | undefined, name: string, data: unknown[]): void {
  try {
    storage?.setItem(PREFIX + name, JSON.stringify({ at: Date.now(), data }));
  } catch {
    // Stockage plein ou interdit : seule la consultation hors ligne est perdue.
  }
}
