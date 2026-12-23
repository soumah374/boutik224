import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import '../../i18n';
import '../../test/server';
import { renderApp } from '../../test/render';

const open = async () => {
  const view = renderApp('/style');
  // Premier chargement de la page à la demande : lent quand la couverture instrumente le code.
  await screen.findByRole(
    'heading',
    { level: 1, name: 'La boîte à outils Boutik224' },
    { timeout: 10_000 },
  );
  return view;
};
const panel = (name: 'Version claire' | 'Version sombre') => screen.getByRole('region', { name });
const light = () => within(panel('Version claire'));

describe('page /style', () => {
  it('s’ouvre sans compte, dans la coque, avec des données dites fictives', async () => {
    const { container } = await open();
    expect(
      screen.getByText('Tous les composants, leurs états et les deux modes de couleur.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('banner')).toBeInTheDocument();
    expect(await screen.findByText(/Données de démonstration ·/)).toBeInTheDocument();
    const phones = container.textContent!.match(/\+224[\s\dX]{8,}/g) ?? [];
    expect(phones.length).toBeGreaterThan(0);
    for (const phone of phones) expect(phone.trim()).toBe('+224 6XX XX XX XX');
  });

  it('montre côte à côte la version claire et la version sombre, sans toucher au thème', async () => {
    await open();
    expect(panel('Version claire')).toHaveAttribute('data-theme', 'light');
    expect(panel('Version sombre')).toHaveAttribute('data-theme', 'dark');
    expect(document.documentElement).not.toHaveAttribute('data-theme');
  });

  it.each(['Version claire', 'Version sombre'] as const)(
    '%s : tous les composants',
    async (name) => {
      await open();
      const inside = within(panel(name));
      for (const section of [
        'Boutons',
        'Champs et saisie',
        'Métiers et badges',
        'Cartes et avis',
        'Fidélité et QR code',
        'Navigation et fenêtres',
        'Messages et états',
        'Tableau de données',
      ]) {
        expect(inside.getByRole('heading', { level: 3, name: section })).toBeInTheDocument();
      }
      for (const button of ['Publier', 'Voir les annonces', 'Plus tard', 'Supprimer'])
        expect(inside.getAllByRole('button', { name: button }).length).toBeGreaterThan(0);
      expect(inside.getByRole('button', { name: 'Indisponible' })).toBeDisabled();
      expect(inside.getByRole('button', { name: 'Chargement…' })).toHaveAttribute(
        'aria-busy',
        'true',
      );
      expect(inside.getByRole('textbox', { name: 'Nom complet' })).toHaveAttribute(
        'placeholder',
        'Ex. Aïcha Bah',
      );
      expect(inside.getByText('Saisissez 9 chiffres après +224.')).toBeInTheDocument();
      expect(inside.getByText('Le code doit contenir 6 chiffres.')).toBeInTheDocument();
      expect(inside.getAllByRole('table').length).toBeGreaterThan(0);
      expect(await inside.findByRole('img', { name: /QR code/ })).toBeInTheDocument();
    },
  );

  it('aucune violation axe, ni repère en double', async () => {
    const { container } = await open();
    await screen.findAllByRole('img', { name: /QR code/ });
    expect(await axe(container)).toHaveNoViolations();
  }, 30_000);

  it('ouvre les filtres, la confirmation et un message temporaire', async () => {
    await open();
    await userEvent.click(light().getByRole('button', { name: 'Filtrer' }));
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Voir les résultats' }),
    );
    await userEvent.click(light().getByRole('button', { name: 'Retirer l’annonce' }));
    await userEvent.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Oui, retirer' }),
    );
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByText('Annonce retirée (démonstration).')).toBeInTheDocument();
  });

  it('pose un tampon de démonstration', async () => {
    await open();
    expect(light().getByText('6 tampons sur 10')).toBeInTheDocument();
    await userEvent.click(light().getByRole('button', { name: 'Ajouter un tampon' }));
    expect(light().getByText('7 tampons sur 10')).toBeInTheDocument();
  });
});
