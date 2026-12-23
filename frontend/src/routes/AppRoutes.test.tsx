import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Link, MemoryRouter } from 'react-router-dom';
import { AppProviders } from '../app/AppProviders';
import { createServices } from '../app/services';
import '../i18n';
import { API } from '../test/server';
import { memoryStorage, renderApp } from '../test/render';
import { AppRoutes } from './AppRoutes';

// Simule le fichier d'une page à la demande devenu introuvable (réseau coupé, redéploiement).
vi.mock('../features/auth/LoginPage', () => {
  throw new TypeError('Failed to fetch dynamically imported module');
});

it('une page qui ne se charge pas ne laisse pas un écran blanc', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  renderApp('/connexion');
  expect(await screen.findByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('Impossible d’afficher la page');
  vi.restoreAllMocks();
});

it('changer de page efface l’erreur de la page précédente', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  const services = createServices({ baseUrl: API, storage: memoryStorage() });
  services.tokens.set({ access: 'access-1', refresh: 'refresh-1' });
  render(
    <MemoryRouter initialEntries={['/connexion']}>
      <AppProviders services={services}>
        <Link to="/vitrine/nouvelle">Autre page</Link>
        <AppRoutes />
      </AppProviders>
    </MemoryRouter>,
  );
  await screen.findByRole('button', { name: 'Réessayer' });
  await userEvent.click(screen.getByRole('link', { name: 'Autre page' }));
  expect(screen.queryByText(/Impossible d’afficher la page/)).not.toBeInTheDocument();
  vi.restoreAllMocks();
});
