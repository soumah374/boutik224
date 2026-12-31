import { useQuery } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';

export type Dashboard = components['schemas']['AdminDashboard'];
export type Figures = components['schemas']['AdminFigures'];

export const PERIODS = [7, 30, 90] as const;
export type Period = (typeof PERIODS)[number];
export const DEFAULT_PERIOD: Period = 30;

/** Les chiffres restent en mémoire : le cache disparaît avec la session. */
export function useDashboard(days: Period) {
  const { api } = useServices();
  return useQuery({
    queryKey: ['admin', 'dashboard', days],
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/backoffice/dashboard/', {
        params: { query: { days } },
      });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}
