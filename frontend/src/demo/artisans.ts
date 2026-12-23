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
  /** Texte de la fiche. */
  description: string;
  address: string;
  hours: string;
  badges: ('phone' | 'pro' | 'field')[];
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
    description:
      'Couture sur mesure et retouches, avec un essai avant chaque finition. Aissatou vous accueille dans son atelier près du marché.',
    address: 'Madina, Dixinn',
    hours: 'Lun–Sam · 09:00–18:00',
    badges: ['phone', 'pro', 'field'],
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
    description:
      'Entretien et diagnostic de véhicules, avec un devis expliqué avant la réparation.',
    address: 'Matoto',
    hours: 'Lun–Sam · 08:00–18:30',
    badges: ['phone', 'pro'],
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
    description: 'Dépannage et installation électrique pour les maisons et les petites boutiques.',
    address: 'Ratoma',
    hours: 'Tous les jours · 08:00–19:00',
    badges: ['phone', 'field'],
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
    description: 'Coiffure, tresses et soins sur rendez-vous dans un salon lumineux à Taouyah.',
    address: 'Taouyah, Ratoma',
    hours: 'Mar–Dim · 09:00–19:00',
    badges: ['phone', 'pro', 'field'],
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
    description: 'Cuisine guinéenne du jour, préparée sur place et proposée à emporter.',
    address: 'Madina, Dixinn',
    hours: 'Lun–Sam · 10:00–16:00',
    badges: ['phone', 'field'],
  },
];

export const demoArtisan = (slug: string) => demoArtisans.find((a) => a.slug === slug);
export const demoShopPath = (slug: string) => `/shops/demo-${slug}`;
