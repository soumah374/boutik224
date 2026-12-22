/** Pictogrammes de métiers : Lucide, complété d'un peigne dessiné sur la même grille. */
import {
  CookingPot,
  createLucideIcon,
  Plug,
  Scissors,
  Smartphone,
  Wrench,
  type LucideIcon,
} from 'lucide-react';

const Comb = createLucideIcon('comb', [
  ['rect', { x: '3', y: '6', width: '18', height: '5', rx: '1.5', key: 'back' }],
  ['path', { d: 'M5 11v7M8.5 11v7M12 11v7M15.5 11v7M19 11v7', key: 'teeth' }],
]);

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
  restauration: CookingPot,
  coiffure: Comb,
  telephonie: Smartphone,
};

export function TradePictogram({ trade, size = 24 }: { trade: TradeKind; size?: number }) {
  const Icon = ICONS[trade];
  return <Icon size={size} />;
}
