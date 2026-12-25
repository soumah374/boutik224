import { render } from '@testing-library/react';
import { read } from '../../test/sources';
import { PhotoMotif } from './PhotoMotif';

describe('PhotoMotif', () => {
  // Demande de l'utilisateur : la photo de vitrine suit l'image du modèle Lovable.
  it('le grand dessin du modèle : losanges, chevrons et traits, centré et jamais déformé', () => {
    const { container } = render(<PhotoMotif />);
    const svg = container.querySelector('svg')!;
    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect(svg).toHaveAttribute('viewBox', '0 0 160 40');
    expect(svg).toHaveAttribute('preserveAspectRatio', 'xMidYMid slice');
    for (const shape of ['lozenge', 'chevron', 'stroke']) {
      expect(container.querySelector(`pattern [data-shape='${shape}']`)).not.toBeNull();
    }
  });

  it('or sur la couleur de marque, comme le modèle, dans les deux thèmes', () => {
    const css = read('src/components/ui/PhotoMotif.module.css');
    expect(css).toMatch(/\.ground {[^}]*fill: var\(--brand\)/);
    expect(css).toMatch(/stroke: var\(--accent\)/);
  });
});
