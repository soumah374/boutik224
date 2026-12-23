import { render, screen, waitFor } from '@testing-library/react';
import { axe } from 'vitest-axe';
import '../../i18n';
import { read } from '../../test/sources';
import { QrCode } from './QrCode';

describe('QrCode', () => {
  it('dessine la valeur reçue, après un squelette', async () => {
    const { container } = render(<QrCode value="https://exemple.test/a" label="QR de la carte" />);
    expect(screen.getByRole('status', { name: 'Chargement' })).toBeInTheDocument();
    const image = await screen.findByRole('img', { name: 'QR de la carte' });
    expect(image.querySelector('path')!.getAttribute('d')!.length).toBeGreaterThan(100);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('change de dessin avec la valeur', async () => {
    const { rerender } = render(<QrCode value="A" label="QR" />);
    const first = (await screen.findByRole('img')).querySelector('path')!.getAttribute('d');
    rerender(<QrCode value="B" label="QR" />);
    await waitFor(() =>
      expect(screen.getByRole('img').querySelector('path')!.getAttribute('d')).not.toBe(first),
    );
  });

  it('valeur impossible à encoder : message, pas d’image', async () => {
    render(<QrCode value={'x'.repeat(8000)} label="QR" />);
    expect(await screen.findByRole('alert')).toHaveTextContent('QR code indisponible');
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    // Déjà dans une zone d'alerte : pas de seconde zone d'annonce à l'intérieur.
    expect(screen.getByRole('alert').querySelector('[aria-live]')).toBeNull();
  });

  it('la bibliothèque n’est chargée qu’à la demande', () => {
    expect(read('src/components/ui/QrCode.tsx')).not.toMatch(/^import .* from 'uqr'/m);
    expect(read('src/components/ui/QrCode.tsx')).toContain("import('uqr')");
  });
});
