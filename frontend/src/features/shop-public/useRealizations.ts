/** Les réalisations d'une vitrine, relues ici : rien d'inexploitable n'arrive à l'écran. */
import { useQuery } from '@tanstack/react-query';
import { isNotFound } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { parseThumbnails } from './thumbnails';

export interface Realization {
  id: number;
  caption: string;
  src: string;
  srcSet: string;
}

/** Bornes du contrat. */
export const MAX_REALIZATIONS = 30;
const MAX_CAPTION = 200;

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

function parse(raw: unknown): Realization[] {
  if (!isObject(raw) || !Number.isSafeInteger(raw.id)) return [];
  const images = parseThumbnails(raw.images);
  if (!images) return [];
  const caption = typeof raw.caption === 'string' ? raw.caption.trim() : '';
  return [
    {
      id: raw.id as number,
      caption: Array.from(caption).slice(0, MAX_CAPTION).join(''),
      src: images.src,
      srcSet: images.srcSet,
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
