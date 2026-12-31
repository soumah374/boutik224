import { http, HttpResponse } from 'msw';
import type { components } from '../../api/generated/schema';
import { API, exampleProfile } from '../../test/server';

type Dashboard = components['schemas']['AdminDashboard'];

export const adminProfile = { ...exampleProfile, full_name: 'Fanta Camara', role: 'admin' };

/** L'exemple de la passation BE-066, avec une période précédente qui montre chaque cas. */
export const exampleDashboard: Dashboard = {
  period: {
    from: '2026-12-02',
    to: '2026-12-31',
    signups: { total: 120, client: 104, pro: 14, ambassador: 2 },
    active_pros: 42,
    retention: 0.7632,
    reviews: 61,
    review_average: 4.38,
    revenue: { collected: 850000, refunded: 50000, net: 800000 },
    sms: { sent: 1930, cost: 482500, providers_without_price: [] },
  },
  previous: {
    from: '2026-11-02',
    to: '2026-12-01',
    signups: { total: 100, client: 90, pro: 10, ambassador: 0 },
    active_pros: 40,
    retention: 0.6,
    reviews: 61,
    review_average: 4.5,
    revenue: { collected: 500000, refunded: 25000, net: 475000 },
    sms: { sent: 2000, cost: 500000, providers_without_price: [] },
  },
  active_shops: 57,
  refunds_due: 25000,
};

export const adminHandlers = (dashboard: Dashboard = exampleDashboard) => [
  http.get(`${API}/api/v1/me/`, () => HttpResponse.json(adminProfile)),
  http.get(`${API}/api/v1/backoffice/dashboard/`, () => HttpResponse.json(dashboard)),
];
