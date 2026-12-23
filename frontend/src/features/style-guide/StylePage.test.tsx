import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import '../../i18n';
import '../../test/server';
import { renderApp } from '../../test/render';

const open = async () => {
  const view = renderApp('/style');
  // Premier chargement de la page à la demande : lent quand la couverture instrumente le code.
  await screen.findByRole('heading', { level: 1, name: 'Guide de style' }, { timeout: 10_000 });
  return view;
};

afterEach(() => document.documentElement.removeAttribute('data-theme'));

describe('page /style', () => {
  it('s’ouvre sans compte et signale les données de démonstration', async () => {
    const { container } = await open();
    expect(screen.getAllByText('Données de démonstration').length).toBeGreaterThan(0);
    const phones = container.textContent!.match(/\+224[\s\dX]{8,}/g) ?? [];
    expect(phones.length).toBeGreaterThan(0);
    for (const phone of phones) expect(phone.trim()).toBe('+224 6XX XX XX XX');
  });

  it('montre tous les composants', async () => {
    await open();
    for (const name of [
      'Boutons',
      'Champs',
      'Cartes',
      'Étiquettes, badges et notes',
      'Fidélité et QR code',
      'Navigation et fenêtres',
      'Messages et états',
      'Tableau de données',
    ]) {
      expect(screen.getByRole('heading', { level: 2, name })).toBeInTheDocument();
    }
    expect(screen.getByRole('navigation', { name: 'Navigation principale' })).toBeInTheDocument();
    expect(screen.getAllByRole('table').length).toBeGreaterThan(0);
    expect(await screen.findByRole('img', { name: /QR code/ })).toBeInTheDocument();
    expect(screen.getByText(/^Hors ligne/)).toBeInTheDocument();
  });

  it('aucune violation axe', async () => {
    const { container } = await open();
    await screen.findByRole('img', { name: /QR code/ });
    expect(await axe(container)).toHaveNoViolations();
  }, 20_000);

  it('bascule clair / sombre, sur cette page seulement', async () => {
    const { unmount } = await open();
    const toggle = screen.getByRole('button', { name: 'Thème sombre' });
    await userEvent.click(toggle);
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
    await userEvent.click(screen.getByRole('button', { name: 'Thème clair' }));
    expect(document.documentElement).toHaveAttribute('data-theme', 'light');
    unmount();
    expect(document.documentElement).not.toHaveAttribute('data-theme');
  });

  it('ouvre les filtres, la confirmation et un message temporaire', async () => {
    await open();
    await userEvent.click(screen.getByRole('button', { name: 'Filtrer' }));
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Voir les résultats' }),
    );
    await userEvent.click(screen.getByRole('button', { name: 'Retirer l’annonce' }));
    await userEvent.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Oui, retirer' }),
    );
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByText('Annonce retirée (démonstration).')).toBeInTheDocument();
  });

  it('pose un tampon de démonstration', async () => {
    await open();
    expect(screen.getByText('6 tampons sur 10')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter un tampon' }));
    expect(screen.getByText('7 tampons sur 10')).toBeInTheDocument();
  });
});
