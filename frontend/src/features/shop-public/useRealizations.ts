/** Les réalisations d'une vitrine, relues ici : rien d'inexploitable n'arrive à l'écran. */
import { useQuery } from '@tanstack/react-query';
import { isNotFound } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';

export interface Realization {
  id: number;
  caption: string;
  src: string;
  srcSet: string;
}

/** Bornes du contrat. */
export const MAX_REALIZATIONS = 30;
const MAX_CAPTION = 200;
const WIDTHS = ['200', '600', '1200'];

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

/** Adresse web de l'image, normalisée : aucun espace ne peut couper `srcset`. */
function webUrl(value: unknown): string | undefined {
  if (typeof value !== 'string') return undefined;
  try {
    // Pas de `URL.canParse` : il manque aux téléphones un peu anciens.
    const url = new URL(value);
    return /^https?:$/.test(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}

function parse(raw: unknown): Realization[] {
  if (!isObject(raw) || !Number.isSafeInteger(raw.id) || !isObject(raw.images)) return [];
  const images = raw.images;
  const found = WIDTHS.flatMap((key) => {
    const image = images[key];
    const url = isObject(image) ? webUrl(image.url) : undefined;
    // La clé est la largeur maximale : une petite photo garde la sienne.
    const width = isObject(image) ? image.width : undefined;
    return url && Number.isSafeInteger(width) && Number(width) > 0
      ? [{ key, url, width: Number(width) }]
      : [];
  });
  const main = found.find(({ key }) => key === '600') ?? found[0];
  if (!main) return [];
  const caption = typeof raw.caption === 'string' ? raw.caption.trim() : '';
  return [
    {
      id: raw.id as number,
      caption: Array.from(caption).slice(0, MAX_CAPTION).join(''),
      src: main.url,
      srcSet: found.map(({ url, width }) => `${url} ${width}w`).join(', '),
    },
  ];
}

export const parseRealizations = (raw: unknown[]): Realization[] =>
  raw.flatMap(parse).slice(0, MAX_REALIZATIONS);

export const realizationsKey = (shopId: number, asOwner: boolean) =>
  ['shop-realizations', shopId, asOwner] as const;

/**
 * Dans l'ordre choisi par le commerçant. Vitrine absente ou retirée : aucune. Le public les lit en
 * visiteur, comme la fiche ; le propriétaire avec sa session, seule à ouvrir une vitrine non publiée.
 */
export function useRealizations(shopId: number, asOwner: boolean) {
  const { api } = useServices();
  return useQuery({
    queryKey: realizationsKey(shopId, asOwner),
    queryFn: async (): Promise<Realization[]> => {
      try {
        // Une seule page : le contrat borne la galerie à 30 éléments.
        const { data } = await api.GET('/api/v1/shops/{shop_id}/realizations/', {
          params: { path: { shop_id: shopId } },
          ...(!asOwner && { credentials: 'omit' as const }),
        });
        const results: unknown = data?.results;
        if (!Array.isArray(results)) throw new Error('Réponse inexploitable.');
        return parseRealizations(results);
      } catch (error) {
        if (isNotFound(error)) return [];
        throw error;
      }
    },
  });
}
