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

  it('grand format : losanges, chevrons et traits, centrés et jamais déformés', () => {
    const { container } = render(<Motif variant="fill" />);
    expect(container.querySelector('svg')).toHaveAttribute('preserveAspectRatio', 'xMidYMid slice');
    const pattern = container.querySelector('pattern')!;
    for (const shape of ['lozenge', 'chevron', 'stroke']) {
      expect(pattern.querySelector(`[data-shape='${shape}']`)).not.toBeNull();
    }
    expect(container.querySelector('rect[fill^="url(#"]')).not.toBeNull();
  });

  it('bande : dessin entier dans sa hauteur, répété, jamais agrandi avec l’écran', () => {
    const { container } = render(<Motif />);
    // Avec un viewBox recadré, la bande n'en montrait que des blocs, d'autant plus gros que
    // l'écran est large.
    expect(container.querySelector('svg')).not.toHaveAttribute('viewBox');
    const pattern = container.querySelector('pattern')!;
    expect(pattern).toHaveAttribute('height', '24');
    expect(pattern).toHaveAttribute('patternTransform', 'scale(0.5)');
    expect(read('src/components/ui/Motif.module.css')).toMatch(/\.band {[^}]*height: 12px/);
    for (const shape of ['lozenge', 'heart', 'chevron']) {
      expect(pattern.querySelector(`[data-shape='${shape}']`)).not.toBeNull();
    }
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
