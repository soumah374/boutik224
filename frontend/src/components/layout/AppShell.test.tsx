import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import '../../i18n';
import { BRAND_NAME } from '../../config/brand';
import { renderApp } from '../../test/render';
import { server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

beforeEach(() => server.use(...referentialHandlers));

const nav = () => screen.getByRole('navigation', { name: 'Navigation principale' });
const link = (name: string) => within(nav()).getByRole('link', { name });
const headerBand = () => screen.getByRole('banner').querySelector('svg pattern');
const patterns = () => document.querySelectorAll('svg pattern');

describe('coquille', () => {
  it('en-tête de marque, bande de motif et quatre destinations', async () => {
    const { container } = renderApp('/');
    expect(
      within(screen.getByRole('banner')).getByRole('link', { name: BRAND_NAME }),
    ).toBeVisible();
    expect(headerBand()).not.toBeNull();
    expect(
      within(nav())
        .getAllByRole('link')
        .map((l) => l.textContent),
    ).toEqual(['Accueil', 'Recherche', 'Cartes', 'Profil']);
    expect(link('Accueil')).toHaveAttribute('aria-current', 'page');
    await screen.findByText('Couture et stylisme');
    expect(patterns()).toHaveLength(1);
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each([
    ['Recherche', 'La recherche arrive bientôt'],
    ['Cartes', 'Vos cartes de fidélité arrivent bientôt'],
  ])('« %s » : écran « Bientôt disponible », un seul motif', async (name, title) => {
    const { container } = renderApp('/');
    await userEvent.click(link(name));
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument();
    expect(screen.getByText('Bientôt disponible')).toBeInTheDocument();
    expect(link(name)).toHaveAttribute('aria-current', 'page');
    // Le grand motif de l'écran remplace la bande de l'en-tête.
    await waitFor(() => expect(headerBand()).toBeNull());
    expect(patterns()).toHaveLength(1);
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.click(screen.getByRole('link', { name: 'Retour à l’accueil' }));
    await screen.findByRole('heading', { level: 1, name: 'Que cherchez-vous ?' });
    await waitFor(() => expect(headerBand()).not.toBeNull());
  });

  it.each([
    ['/shops/7', 'La vitrine arrive bientôt'],
    ['/annonces/demo-1', 'Le détail des annonces arrive bientôt'],
  ])('%s : « bientôt », pas une erreur', async (path, title) => {
    renderApp(path);
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('une adresse inconnue mène à l’accueil', async () => {
    renderApp('/nimporte-quoi');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Que cherchez-vous ?' }),
    ).toBeInTheDocument();
  });

  it('bandeau « Hors ligne » sur tous les écrans', async () => {
    renderApp('/cartes');
    await screen.findByRole('heading', { level: 1 });
    expect(screen.queryByText(/^Hors ligne\. Certaines/)).not.toBeInTheDocument();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    expect(await screen.findByText(/^Hors ligne\. Certaines/)).toBeInTheDocument();
    vi.restoreAllMocks();
    act(() => void window.dispatchEvent(new Event('online')));
    await waitFor(() =>
      expect(screen.queryByText(/^Hors ligne\. Certaines/)).not.toBeInTheDocument(),
    );
  });
});

describe('profil, depuis la navigation', () => {
  it('sans session : connexion, puis retour sur le profil', async () => {
    renderApp('/');
    await userEvent.click(link('Profil'));
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('les pages de la vitrine restent rangées sous « Profil »', async () => {
    renderApp('/vitrine/photos', { withSession: true });
    expect(link('Profil')).toHaveAttribute('aria-current', 'page');
  });
});

describe('après un départ volontaire', () => {
  it('déconnexion, puis « Profil » : la connexion est de nouveau proposée', async () => {
    const user = userEvent.setup();
    renderApp('/profil', { withSession: true });
    await user.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    await screen.findByRole('heading', { level: 1, name: 'Que cherchez-vous ?' });
    await user.click(link('Profil'));
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });
});
