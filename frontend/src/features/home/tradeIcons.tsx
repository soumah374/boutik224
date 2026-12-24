/** Correspondance entre les codes de métiers de l'API et les pictogrammes. */
import {
  Bike,
  BrickWall,
  Camera,
  Croissant,
  Droplets,
  Flame,
  Footprints,
  Gem,
  Grid3x3,
  Hammer,
  PaintRoller,
  Shirt,
  Sofa,
  Sparkles,
  Store,
  type LucideIcon,
} from 'lucide-react';
import { TradePictogram, type TradeKind } from '../../components/ui/TradePictogram';

const DRAWN: Record<string, TradeKind> = {
  couture: 'couture',
  coiffure: 'coiffure',
  mecanique: 'mecanique',
  'mecanique-auto': 'mecanique',
  'electricite-batiment': 'electricite',
  'restauration-traiteur': 'restauration',
  'reparation-telephone': 'telephonie',
};

const OTHERS: Record<string, LucideIcon> = {
  maconnerie: BrickWall,
  menuiserie: Hammer,
  soudure: Flame,
  'soudure-ferronnerie': Flame,
  plomberie: Droplets,
  'mecanique-moto': Bike,
  'boulangerie-patisserie': Croissant,
  'teinturerie-blanchisserie': Shirt,
  photographie: Camera,
  cordonnerie: Footprints,
  'peinture-batiment': PaintRoller,
  carrelage: Grid3x3,
  'tapisserie-ameublement': Sofa,
  'bijouterie-orfevrerie': Gem,
  'esthetique-maquillage': Sparkles,
};

/** Métier inconnu (ajouté au référentiel après cette version) : une échoppe, neutre. */
export function TradeIcon({ code, size = 28 }: { code: string; size?: number }) {
  const drawn = Object.hasOwn(DRAWN, code) ? DRAWN[code] : undefined;
  if (drawn) return <TradePictogram trade={drawn} size={size} />;
  const Icon = (Object.hasOwn(OTHERS, code) ? OTHERS[code] : undefined) ?? Store;
  return <Icon size={size} />;
}
