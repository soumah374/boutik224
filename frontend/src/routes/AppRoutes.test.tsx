import { screen } from '@testing-library/react';
import '../i18n';
import '../test/server';
import { renderApp } from '../test/render';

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
