import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { ApiError } from '../../api/errors';
import '../../i18n';
import { read } from '../../test/sources';
import { LoyaltyCard } from './LoyaltyCard';

const card = { shopName: 'Coiffure Fanta', stamps: 6, total: 10, reward: 'Une coiffure offerte' };

describe('LoyaltyCard', () => {
  it('annonce « 6 sur 10 » en texte ; les ronds sont décoratifs', async () => {
    const { container } = render(<LoyaltyCard {...card} />);
    expect(screen.getByRole('article', { name: 'Coiffure Fanta' })).toBeInTheDocument();
    expect(screen.getByText('6 sur 10 tampons')).toBeInTheDocument();
    expect(container).toHaveTextContent('Encore 4 tampons');
    expect(container).toHaveTextContent('Une coiffure offerte');
    const slots = container.querySelectorAll('[data-stamp]');
    expect(slots).toHaveLength(10);
    expect(slots[0]!.parentElement).toHaveAttribute('aria-hidden', 'true');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('un tampon posé se distingue par sa coche, pas par sa seule couleur', () => {
    const { container } = render(<LoyaltyCard {...card} />);
    expect(container.querySelectorAll('[data-stamp="filled"] svg')).toHaveLength(6);
    const empty = container.querySelectorAll('[data-stamp="empty"]');
    // La dernière case libre montre le cadeau : le but se voit.
    expect(empty[empty.length - 1]!.querySelector('.lucide-gift')).not.toBeNull();
    expect(container.querySelectorAll('[data-stamp="empty"] svg')).toHaveLength(1);
  });

  it.each([
    [5, '5'],
    [10, '5'],
    [12, '6'],
  ])('programme de %i tampons : %s cases par rangée', (total, columns) => {
    const { container } = render(<LoyaltyCard {...card} stamps={2} total={total} />);
    expect(container.querySelectorAll('[data-stamp]')).toHaveLength(total);
    expect(container.querySelector('[data-columns]')).toHaveAttribute('data-columns', columns);
  });

  it('lieu, pictogramme et action sous la carte, quand on les donne', () => {
    render(
      <LoyaltyCard {...card} subtitle="Taouyah" icon={<svg data-testid="trade" />} headingLevel={2}>
        <a href="/x">Voir</a>
      </LoyaltyCard>,
    );
    const article = screen.getByRole('article', { name: 'Coiffure Fanta' });
    expect(article).toHaveTextContent('Taouyah');
    expect(screen.getByTestId('trade').closest('[aria-hidden]')).not.toBeNull();
    expect(article).toContainElement(screen.getByRole('link', { name: 'Voir' }));
  });

  it('carte pleine : récompense disponible', () => {
    render(<LoyaltyCard {...card} stamps={10} />);
    expect(screen.getByText('Récompense disponible')).toBeInTheDocument();
  });

  it('jamais plus de tampons que de cases', () => {
    const { container } = render(<LoyaltyCard {...card} stamps={14} />);
    expect(container.querySelectorAll('[data-stamp="filled"]')).toHaveLength(10);
    expect(screen.getByText('10 sur 10 tampons')).toBeInTheDocument();
  });

  it('seul le tampon qui vient d’être posé est animé, et pas si l’on réduit les animations', () => {
    const { container } = render(<LoyaltyCard {...card} justStamped />);
    const animated = container.querySelectorAll('[data-new="true"]');
    expect(animated).toHaveLength(1);
    expect(animated[0]).toBe(container.querySelectorAll('[data-stamp="filled"]')[5]);
    expect(read('src/components/ui/LoyaltyCard.module.css')).toMatch(
      /@media \(prefers-reduced-motion: reduce\)\s*{[^}]*{[^}]*animation: none/,
    );
  });

  it('chargement et erreur', async () => {
    const onRetry = vi.fn();
    const { rerender } = render(<LoyaltyCard loading />);
    expect(screen.getByRole('status', { name: 'Chargement' })).toBeInTheDocument();
    rerender(<LoyaltyCard error="Carte indisponible." onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Carte indisponible.');
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(onRetry).toHaveBeenCalled();
  });

  it('erreur annoncée une seule fois, et reconnexion quand réessayer ne peut plus aboutir', () => {
    const cause = new ApiError({ status: 0, code: 'http_error', message: 'x', reconnect: true });
    const { container } = render(
      <LoyaltyCard error="Session perdue." cause={cause} onRetry={() => undefined} />,
    );
    expect(container.querySelector('[role="alert"] [aria-live]')).toBeNull();
    expect(screen.getByRole('button', { name: 'Se reconnecter' })).toBeInTheDocument();
  });
});
