import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { axe } from 'vitest-axe';
import '../../i18n';
import { ArtisanCard } from './ArtisanCard';
import { Badge } from './Badge';
import { ListingCard } from './ListingCard';
import { Rating } from './Rating';
import { Review } from './Review';
import { TradePictogram, TRADES } from './TradePictogram';
import { TradeTag } from './TradeTag';

const inRouter = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe('pictogrammes et étiquette de métier', () => {
  it.each(TRADES)('%s : dessiné sur la grille Lucide, décoratif', (trade) => {
    const { container } = render(<TradePictogram trade={trade} />);
    const svg = container.querySelector('svg')!;
    expect(svg).toHaveAttribute('viewBox', '0 0 24 24');
    expect(svg).toHaveAttribute('aria-hidden', 'true');
  });

  it('six métiers : ciseaux, clé, prise, marmite, peigne, téléphone', () => {
    expect(TRADES).toEqual([
      'couture',
      'mecanique',
      'electricite',
      'restauration',
      'coiffure',
      'telephonie',
    ]);
  });

  it('étiquette simple : un texte, pas de bouton', () => {
    render(<TradeTag trade="couture" label="Couture" />);
    expect(screen.getByText('Couture')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('étiquette à choisir : état annoncé et marqué d’une coche', async () => {
    const onToggle = vi.fn();
    const { container, rerender } = render(
      <TradeTag trade="couture" label="Couture" selected={false} onToggle={onToggle} />,
    );
    const button = screen.getByRole('button', { name: 'Couture' });
    expect(button).toHaveAttribute('aria-pressed', 'false');
    const icons = button.querySelectorAll('svg').length;
    await userEvent.click(button);
    expect(onToggle).toHaveBeenCalledTimes(1);
    rerender(<TradeTag trade="couture" label="Couture" selected onToggle={onToggle} />);
    expect(button).toHaveAttribute('aria-pressed', 'true');
    expect(button.querySelectorAll('svg').length).toBe(icons + 1);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('Badge', () => {
  it.each([
    ['phone', 'Numéro vérifié'],
    ['pro', 'Pro'],
    ['field', 'Vérifié terrain'],
    ['sponsored', 'Sponsorisé'],
  ] as const)('%s : icône et mot « %s »', (kind, text) => {
    const { container } = render(<Badge kind={kind} />);
    expect(container).toHaveTextContent(text);
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });
});

describe('Rating', () => {
  it('écrit la note et le nombre d’avis', async () => {
    const { container } = render(<Rating value={4.5} count={12} />);
    expect(container).toHaveTextContent('4,5/5');
    expect(container).toHaveTextContent('12 avis');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('sans avis', () => {
    const { container } = render(<Rating value={null} />);
    expect(container).toHaveTextContent('Pas encore de note');
  });
});

describe('ListingCard', () => {
  const props = { href: '/annonces/1', title: 'Robe en bazin', price: 150000, place: 'Madina' };

  it('titre cliquable, prix en GNF, quartier', async () => {
    const { container } = inRouter(<ListingCard {...props} />);
    expect(screen.getByRole('link', { name: 'Robe en bazin' })).toHaveAttribute(
      'href',
      '/annonces/1',
    );
    expect(container).toHaveTextContent('150 000 GNF');
    expect(container).toHaveTextContent('Madina');
    expect(screen.queryByText('Sponsorisé')).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('photo chargée à la demande, remplacée par le motif si elle ne vient pas', () => {
    const { container } = inRouter(
      <ListingCard
        {...props}
        sponsored
        image={{ src: '/a.webp', srcSet: '/a.webp 320w, /b.webp 640w', alt: 'Robe bleue' }}
      />,
    );
    const image = screen.getByRole('img', { name: 'Robe bleue' });
    expect(image).toHaveAttribute('loading', 'lazy');
    expect(image).toHaveAttribute('srcset', '/a.webp 320w, /b.webp 640w');
    expect(image).toHaveAttribute('sizes');
    expect(screen.getByText('Sponsorisé')).toBeInTheDocument();
    fireEvent.error(image);
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(container.querySelector('pattern')).not.toBeNull();
  });

  it('métier et « Voir la vitrine » : montrés, sans second lien', () => {
    const { container } = inRouter(
      <ListingCard {...props} tag={<span>Couture</span>} action="Voir la vitrine" />,
    );
    expect(container).toHaveTextContent('Couture');
    expect(screen.getByText('Voir la vitrine')).toBeInTheDocument();
    expect(screen.getByRole('link')).toHaveAccessibleName('Robe en bazin');
  });

  it('`onOpen` remplace la navigation', () => {
    const onOpen = vi.fn();
    const Path = () => <output>{useLocation().pathname}</output>;
    inRouter(
      <>
        <ListingCard {...props} onOpen={onOpen} />
        <Path />
      </>,
    );
    fireEvent.click(screen.getByRole('link'));
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('status')).toHaveTextContent(/^\/$/);
  });

  it.each(['metaKey', 'ctrlKey', 'shiftKey', 'altKey'])(
    'clic avec %s : laissé au navigateur, sans `onOpen`',
    (key) => {
      const onOpen = vi.fn();
      inRouter(<ListingCard {...props} onOpen={onOpen} />);
      fireEvent.click(screen.getByRole('link'), { [key]: true });
      expect(onOpen).not.toHaveBeenCalled();
    },
  );

  it('chargement : squelette annoncé, sans lien', () => {
    inRouter(<ListingCard loading />);
    expect(screen.getByRole('status', { name: 'Chargement' })).toBeInTheDocument();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });
});

describe('ArtisanCard', () => {
  it('nom, métiers, quartier, note et badges', async () => {
    const { container } = inRouter(
      <ArtisanCard
        href="/shops/1"
        name="Atelier Mariama"
        trades={[{ trade: 'couture', label: 'Couture' }]}
        place="Madina"
        rating={4.5}
        reviewCount={3}
        badges={['phone', 'field']}
      />,
    );
    expect(screen.getByRole('link', { name: 'Atelier Mariama' })).toHaveAttribute(
      'href',
      '/shops/1',
    );
    for (const text of ['Couture', 'Madina', '4,5/5', 'Numéro vérifié', 'Vérifié terrain']) {
      expect(container).toHaveTextContent(text);
    }
    // Sans photo, le pictogramme du métier ; la note est écrite, sans étoiles.
    expect(container.querySelector('[data-thumb] .lucide-scissors')).not.toBeNull();
    expect(container.querySelector('.lucide-star')).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('chargement', () => {
    inRouter(<ArtisanCard loading />);
    expect(screen.getByRole('status', { name: 'Chargement' })).toBeInTheDocument();
  });
});

describe('Review', () => {
  it('auteur, date de Conakry, note et texte brut', async () => {
    const onReport = vi.fn();
    const { container } = render(
      <Review
        author="Aïssatou"
        date="2026-12-01T23:30:00Z"
        rating={5}
        text="<b>Très</b> bien."
        onReport={onReport}
      />,
    );
    expect(screen.getByRole('article', { name: 'Aïssatou' })).toBeInTheDocument();
    expect(container).toHaveTextContent('1 décembre 2026');
    expect(container).toHaveTextContent('<b>Très</b> bien.');
    expect(container.querySelector('b')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Signaler' }));
    expect(onReport).toHaveBeenCalled();
    expect(await axe(container)).toHaveNoViolations();
  });
});
