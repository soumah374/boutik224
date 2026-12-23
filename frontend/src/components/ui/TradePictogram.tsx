/** Pictogrammes de métiers de la maquette, tracés sur la grille de 24 de Lucide. */
import { createLucideIcon, type LucideIcon } from 'lucide-react';

const icon = (name: string, ...paths: string[]) =>
  createLucideIcon(
    name,
    paths.map((d, key) => ['path', { d, key: String(key) }]),
  );

const Scissors = icon(
  'scissors',
  'M4 7a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  'M4 17a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  'm9.5 9.5 10 10M9.5 14.5l10-10M14 12l5-5',
);
const Comb = icon(
  'comb',
  'M5 4h14M7 4v5m3-5v6m3-6v6m3-6v5m3-5v5M5 9c0 3 2 4 4 4v7h6v-7c2 0 4-1 4-4M9 20h6',
);
const Wrench = icon(
  'wrench',
  'M14.7 6.3a5 5 0 0 0-6.4 6.4L3 18l3 3 5.3-5.3a5 5 0 0 0 6.4-6.4l-3 3-3-3 3-3Z',
  'm14 16 5 5m-2-7 4 4',
);
const Plug = icon('plug', 'M8 3v5m8-5v5M6 8h12v3a6 6 0 0 1-6 6v4M9 21h6', 'm12 10-2 3h4l-2 3');
const Bowl = icon(
  'cooking-pot',
  'M4 10h16v3a8 8 0 0 1-16 0v-3ZM2 10h20M8 6c0-2 2-2 2-4m4 4c0-2 2-2 2-4M7 21h10',
);
const Phone = icon(
  'smartphone',
  'M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Z',
  'M10 5h4m-3 14h2',
);

export const TRADES = [
  'couture',
  'mecanique',
  'electricite',
  'restauration',
  'coiffure',
  'telephonie',
] as const;

/** Clé de dessin propre à l'interface, sans lien avec les codes du référentiel de l'API. */
export type TradeKind = (typeof TRADES)[number];

const ICONS: Record<TradeKind, LucideIcon> = {
  couture: Scissors,
  mecanique: Wrench,
  electricite: Plug,
  restauration: Bowl,
  coiffure: Comb,
  telephonie: Phone,
};

export function TradePictogram({ trade, size = 24 }: { trade: TradeKind; size?: number }) {
  const Icon = ICONS[trade];
  return <Icon size={size} />;
}
