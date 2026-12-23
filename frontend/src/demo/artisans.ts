/** Artisans fictifs : noms, lieux, distances et notes d'exemple. Jamais livrés en production. */
import type { TradeKind } from '../components/ui/TradePictogram';

export interface DemoArtisan {
  slug: string;
  name: string;
  trade: TradeKind;
  tradeLabel: string;
  /** Codes du référentiel, pour que les choix de l'accueil les filtrent. */
  trades: string[];
  commune: string;
  quartier: string;
  place: string;
  distance: string;
  rating: number;
  reviews: number;
}

export const demoArtisans: DemoArtisan[] = [
  {
    slug: 'aissatou',
    name: 'Aissatou Diallo',
    trade: 'couture',
    tradeLabel: 'Couture',
    trades: ['couture'],
    commune: 'matam',
    quartier: 'matam-madina',
    place: 'Madina',
    distance: '1,2 km',
    rating: 4.8,
    reviews: 32,
  },
  {
    slug: 'mamadou',
    name: 'Mamadou Barry',
    trade: 'mecanique',
    tradeLabel: 'Mécanique',
    trades: ['mecanique-auto', 'mecanique-moto', 'mecanique'],
    commune: 'matoto',
    quartier: 'matoto-centre',
    place: 'Matoto',
    distance: '4,8 km',
    rating: 4.7,
    reviews: 19,
  },
  {
    slug: 'ibrahima',
    name: 'Ibrahima Sow',
    trade: 'electricite',
    tradeLabel: 'Électricité',
    trades: ['electricite-batiment'],
    commune: 'ratoma',
    quartier: 'ratoma-kipe',
    place: 'Ratoma',
    distance: '3,1 km',
    rating: 4.9,
    reviews: 24,
  },
  {
    slug: 'mariam',
    name: 'Mariam Camara',
    trade: 'coiffure',
    tradeLabel: 'Coiffure',
    trades: ['coiffure'],
    commune: 'ratoma',
    quartier: 'ratoma-taouyah',
    place: 'Taouyah',
    distance: '2,4 km',
    rating: 4.6,
    reviews: 27,
  },
  {
    slug: 'fatoumata',
    name: 'Fatoumata Keita',
    trade: 'restauration',
    tradeLabel: 'Restauration',
    trades: ['restauration-traiteur'],
    commune: 'matam',
    quartier: 'matam-madina',
    place: 'Madina',
    distance: '0,8 km',
    rating: 4.7,
    reviews: 16,
  },
];

export const demoArtisan = (slug: string) => demoArtisans.find((a) => a.slug === slug);
export const demoShopPath = (slug: string) => `/shops/demo-${slug}`;
