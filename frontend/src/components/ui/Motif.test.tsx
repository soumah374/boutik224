import { render, screen } from '@testing-library/react';
import { axe } from 'vitest-axe';
import { read } from '../../test/sources';
import { Motif } from './Motif';

describe('Motif', () => {
  it('est décoratif et masqué aux lecteurs d’écran', async () => {
    const { container } = render(<Motif />);
    const svg = container.querySelector('svg')!;
    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect(svg).toHaveAttribute('focusable', 'false');
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(container).toHaveTextContent('');
    expect(await axe(container)).toHaveNoViolations();
  });

  // Avec un viewBox recadré, on n'en voyait que des blocs, d'autant plus gros que l'écran est large.
  it.each([
    ['band', 'scale(0.5)'],
    ['fill', 'scale(2)'],
  ] as const)('%s : même dessin, répété à taille fixe quel que soit l’écran', (variant, scale) => {
    const { container } = render(<Motif variant={variant} />);
    expect(container.querySelector('svg')).not.toHaveAttribute('viewBox');
    const pattern = container.querySelector('pattern')!;
    expect(pattern).toHaveAttribute('height', '24');
    expect(pattern).toHaveAttribute('patternTransform', scale);
    for (const shape of ['lozenge', 'heart', 'chevron']) {
      expect(pattern.querySelector(`[data-shape='${shape}']`)).not.toBeNull();
    }
  });

  it('cadre : le dessin de la bande repart de chaque bord, d’un seul motif', () => {
    const { container } = render(<Motif variant="border" />);
    expect(container.querySelectorAll('pattern')).toHaveLength(1);
    expect(container.querySelector('pattern')).toHaveAttribute('patternTransform', 'scale(0.5)');
    // Une bande de 12 px sur chaque côté : jamais un fragment de grand dessin.
    expect(container.querySelectorAll('[data-side]')).toHaveLength(4);
  });

  it('la bande a la hauteur exacte du dessin', () => {
    expect(read('src/components/ui/Motif.module.css')).toMatch(/\.band {[^}]*height: 12px/);
  });

  it('deux motifs sur la même page ne partagent pas leur identifiant', () => {
    const { container } = render(
      <>
        <Motif />
        <Motif variant="fill" />
      </>,
    );
    const [first, second] = [...container.querySelectorAll('pattern')];
    expect(first!.id).not.toBe(second!.id);
  });

  it('n’est jamais présenté comme un tissu existant', () => {
    for (const file of ['Motif.tsx', 'Motif.module.css']) {
      expect(read(`src/components/ui/${file}`)).not.toMatch(/l[eé]ppi/i);
    }
  });
});
