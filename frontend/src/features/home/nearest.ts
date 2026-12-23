import type { Commune } from '../shop/referentialsApi';

/** Au-delà, aucun quartier du référentiel n'est raisonnablement « près de chez moi ». */
const MAX_KM = 15;

export interface Point {
  lat: number;
  lng: number;
}

/** Distance approchée en kilomètres (projection plane), suffisante à l'échelle d'une ville. */
function km(a: Point, b: Point): number {
  const x = (b.lng - a.lng) * Math.cos((((a.lat + b.lat) / 2) * Math.PI) / 180);
  return Math.hypot(x, b.lat - a.lat) * 111.2;
}

/** Quartier au centre le plus proche. Le calcul reste sur le téléphone. */
export function nearestQuartier(communes: Commune[], position: Point) {
  let best: { commune: string; quartier: string; distance: number } | undefined;
  for (const commune of communes) {
    for (const { code, centroid } of commune.quartiers) {
      if (!centroid) continue;
      const distance = km(position, centroid);
      if (!best || distance < best.distance) {
        best = { commune: commune.code, quartier: code, distance };
      }
    }
  }
  return best && best.distance <= MAX_KM ? best : undefined;
}
