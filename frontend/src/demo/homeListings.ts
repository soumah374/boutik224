/** Annonces fictives : titres et prix d'exemple, rattachées aux artisans fictifs. */
export interface DemoHomeListing {
  id: number;
  title: string;
  price: number;
  kind: 'Service' | 'Neuf';
  artisan: string;
}

export const demoHomeListings: DemoHomeListing[] = [
  {
    id: 1,
    artisan: 'aissatou',
    title: 'Robe sur mesure, tissu au choix',
    price: 250000,
    kind: 'Service',
  },
  {
    id: 2,
    artisan: 'aissatou',
    title: 'Retouche express en 24 heures',
    price: 35000,
    kind: 'Service',
  },
  {
    id: 3,
    artisan: 'mamadou',
    title: 'Vidange complète et contrôle',
    price: 180000,
    kind: 'Service',
  },
  {
    id: 4,
    artisan: 'ibrahima',
    title: 'Installation d’un tableau électrique',
    price: 400000,
    kind: 'Service',
  },
  {
    id: 5,
    artisan: 'mariam',
    title: 'Tresses collées et soin du cuir chevelu',
    price: 150000,
    kind: 'Service',
  },
  { id: 6, artisan: 'fatoumata', title: 'Plat du jour à emporter', price: 45000, kind: 'Neuf' },
  { id: 7, artisan: 'mamadou', title: 'Réparation des freins', price: 120000, kind: 'Service' },
];
