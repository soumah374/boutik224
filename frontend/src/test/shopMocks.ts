/**
 * Données et handlers MSW des référentiels et des vitrines. Les valeurs reprennent les exemples
 * de openapi/schema.yml ; chaque test les surcharge avec `server.use(...)`.
 */
import { http, HttpResponse } from 'msw';
import { API } from './server';

export const exampleCommunes = [
  {
    code: 'kaloum',
    name: 'Kaloum',
    centroid: { lat: 9.509, lng: -13.712 },
    quartiers: [
      { code: 'kaloum-almamya', name: 'Almamya', centroid: { lat: 9.512, lng: -13.708 } },
      { code: 'kaloum-boulbinet', name: 'Boulbinet', centroid: { lat: 9.505, lng: -13.715 } },
    ],
  },
  {
    code: 'matam',
    name: 'Matam',
    centroid: { lat: 9.54, lng: -13.65 },
    quartiers: [
      { code: 'matam-hamdallaye', name: 'Hamdallaye', centroid: { lat: 9.55, lng: -13.66 } },
    ],
  },
];

export const exampleTrades = [
  { code: 'couture', name: 'Couture et stylisme' },
  { code: 'coiffure', name: 'Coiffure' },
  { code: 'menuiserie', name: 'Menuiserie' },
  { code: 'maconnerie', name: 'Maçonnerie' },
  { code: 'soudure', name: 'Soudure' },
  { code: 'mecanique', name: 'Mécanique' },
];

export const exampleCategories = [
  {
    code: 'alimentation',
    name: 'Alimentation',
    children: [{ code: 'boissons', name: 'Boissons' }],
  },
];

export const exampleShop = {
  id: 7,
  name: 'Atelier Mariama',
  description: 'Couture sur mesure et retouches.',
  status: 'phone_verified',
  trades: ['couture'],
  trade_details: [{ code: 'couture', name: 'Couture et stylisme', is_active: true }],
  quartier: { code: 'kaloum-almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: { lat: 9.5092, lng: -13.7122 },
  opening_hours: { mon: [['08:00', '18:00']] },
  phone: '+224622123456',
  whatsapp_url: 'https://wa.me/224622123456',
  photos: [
    {
      id: 3,
      key: '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11',
      images: {
        '200': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/200.webp',
          width: 200,
          height: 150,
        },
        '600': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/600.webp',
          width: 600,
          height: 450,
        },
        '1200': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/1200.webp',
          width: 1200,
          height: 900,
        },
      },
    },
  ],
};

export const referentialHandlers = [
  http.get(`${API}/api/v1/ref/communes/`, () => HttpResponse.json(exampleCommunes)),
  http.get(`${API}/api/v1/ref/trades/`, () => HttpResponse.json(exampleTrades)),
  http.get(`${API}/api/v1/ref/categories/`, () => HttpResponse.json(exampleCategories)),
];
