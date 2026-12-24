/**
 * Données de démonstration : noms, prix, notes et numéros sont fictifs. Elles suivent les
 * propriétés des composants, pas les réponses de l'API, et ne sont chargées que par /style.
 */
import { CreditCard, House, Search, User } from 'lucide-react';
import type { ArtisanCardContent } from '../components/ui/ArtisanCard';
import type { NavItem } from '../components/ui/BottomNav';
import type { ListingCardContent } from '../components/ui/ListingCard';
import type { LoyaltyCardContent } from '../components/ui/LoyaltyCard';
import type { TradeKind } from '../components/ui/TradePictogram';

export const DEMO_PHONE = '+224 6XX XX XX XX';

export const demoTrades: { trade: TradeKind; label: string }[] = [
  { trade: 'couture', label: 'Couture' },
  { trade: 'mecanique', label: 'Mécanique' },
  { trade: 'electricite', label: 'Électricité' },
  { trade: 'restauration', label: 'Restauration' },
  { trade: 'coiffure', label: 'Coiffure' },
  { trade: 'telephonie', label: 'Téléphonie' },
];

export const demoCommunes = ['Kaloum', 'Dixinn', 'Matam', 'Ratoma', 'Matoto'];

export const demoListing: ListingCardContent = {
  href: '#annonce-exemple',
  title: 'Boubou brodé sur mesure',
  price: 150000,
  place: 'Madina',
};

export const demoSponsored: ListingCardContent = {
  href: '#annonce-sponsorisee',
  title: 'Révision complète de moto',
  price: 85000,
  place: 'Matoto',
  sponsored: true,
};

export const demoArtisan: ArtisanCardContent = {
  href: '#vitrine-exemple',
  name: 'Atelier d’exemple « Fil d’or »',
  trades: [demoTrades[0]!],
  place: 'Madina',
  rating: 4.5,
  reviewCount: 12,
  badges: ['phone', 'field', 'pro'],
};

export const demoReview = {
  author: 'Cliente d’exemple',
  date: '2026-12-01T10:00:00Z',
  rating: 4,
  text: 'Exemple d’avis : travail soigné et livré à temps.',
};

export const demoLoyalty: LoyaltyCardContent = {
  shopName: 'Salon d’exemple à Taouyah',
  stamps: 6,
  total: 10,
  reward: 'La onzième coiffure est offerte.',
};

export const demoQrValue = 'https://exemple.invalid/demonstration/carte';

export const demoNav: NavItem[] = [
  { to: '#accueil', label: 'Accueil', icon: House },
  { to: '#recherche', label: 'Recherche', icon: Search },
  { to: '#cartes', label: 'Cartes', icon: CreditCard },
  { to: '#profil', label: 'Profil', icon: User },
];

export interface DemoRow {
  id: number;
  title: string;
  place: string;
  price: number;
}

export const demoRows: DemoRow[] = [
  { id: 1, title: 'Boubou brodé', place: 'Madina', price: 150000 },
  { id: 2, title: 'Révision de moto', place: 'Matoto', price: 85000 },
  { id: 3, title: 'Installation de prises', place: 'Ratoma', price: 60000 },
];
