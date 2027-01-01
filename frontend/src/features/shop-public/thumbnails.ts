/** Lecture prudente des miniatures que sert l'API, pour les réalisations comme pour les photos. */
export interface Thumbnails {
  /** La miniature de 600, ou la plus petite connue. */
  src: string;
  srcSet: string;
  /** Adresse par largeur maximale, celles qui sont affichables. */
  urls: Partial<Record<'200' | '600' | '1200', string>>;
}

const WIDTHS = ['200', '600', '1200'] as const;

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

export function parseThumbnails(images: unknown): Thumbnails | undefined {
  if (!isObject(images)) return undefined;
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
  if (!main) return undefined;
  return {
    src: main.url,
    srcSet: found.map(({ url, width }) => `${url} ${width}w`).join(', '),
    urls: Object.fromEntries(found.map(({ key, url }) => [key, url])),
  };
}
