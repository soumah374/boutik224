/** Annonces fictives de l'accueil : noms, prix et lieux d'exemple. */
export interface DemoHomeListing {
  id: number;
  title: string;
  price: number;
  place: string;
  /** Codes du référentiel, pour que les choix de l'accueil les filtrent. */
  commune: string;
  trades: string[];
}

export const demoHomeListings: DemoHomeListing[] = [
  {
    id: 1,
    title: 'Boubou brodé sur mesure',
    price: 150000,
    place: 'Madina',
    commune: 'matam',
    trades: ['couture'],
  },
  {
    id: 2,
    title: 'Révision complète de moto',
    price: 85000,
    place: 'Matoto',
    commune: 'matoto',
    trades: ['mecanique-moto', 'mecanique'],
  },
  {
    id: 3,
    title: 'Installation de prises électriques',
    price: 60000,
    place: 'Ratoma',
    commune: 'ratoma',
    trades: ['electricite-batiment'],
  },
  {
    id: 4,
    title: 'Tresses et soins à domicile',
    price: 75000,
    place: 'Taouyah',
    commune: 'ratoma',
    trades: ['coiffure'],
  },
  {
    id: 5,
    title: 'Table en bois sur mesure',
    price: 450000,
    place: 'Matoto',
    commune: 'matoto',
    trades: ['menuiserie'],
  },
  {
    id: 6,
    title: 'Riz gras pour dix personnes',
    price: 200000,
    place: 'Camayenne',
    commune: 'dixinn',
    trades: ['restauration-traiteur'],
  },
  {
    id: 7,
    title: 'Réparation d’écran de téléphone',
    price: 120000,
    place: 'Madina',
    commune: 'matam',
    trades: ['reparation-telephone'],
  },
];
