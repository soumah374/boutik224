import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Phone } from 'lucide-react';
import { axe } from 'vitest-axe';
import '../../i18n';
import { read, withoutComments } from '../../test/sources';
import { Button } from './Button';

describe('Button', () => {
  it.each(['primary', 'secondary', 'quiet', 'danger'] as const)(
    '%s : un mot et une icône décorative, sans violation axe',
    async (variant) => {
      const { container } = render(
        <Button variant={variant} icon={Phone}>
          Appeler
        </Button>,
      );
      const button = screen.getByRole('button', { name: 'Appeler' });
      expect(button).toHaveAttribute('type', 'button');
      expect(button.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
      expect(await axe(container)).toHaveNoViolations();
    },
  );

  it('répond au clic et au clavier', async () => {
    const onClick = vi.fn();
    render(
      <Button icon={Phone} onClick={onClick}>
        Appeler
      </Button>,
    );
    await userEvent.tab();
    expect(screen.getByRole('button')).toHaveFocus();
    await userEvent.keyboard('{Enter}');
    await userEvent.keyboard(' ');
    expect(onClick).toHaveBeenCalledTimes(2);
  });

  it('désactivé : aucun clic', async () => {
    const onClick = vi.fn();
    render(
      <Button icon={Phone} disabled onClick={onClick}>
        Appeler
      </Button>,
    );
    expect(screen.getByRole('button')).toBeDisabled();
    await userEvent.click(screen.getByRole('button'));
    expect(onClick).not.toHaveBeenCalled();
  });

  it('chargement : dit ce qui se passe, garde le focus et n’envoie pas deux fois', async () => {
    const onSubmit = vi.fn((e: React.FormEvent) => e.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <Button type="submit" icon={Phone} loading loadingLabel="Envoi…">
          Publier
        </Button>
      </form>,
    );
    const button = screen.getByRole('button', { name: 'Envoi…' });
    expect(button).toHaveAttribute('aria-busy', 'true');
    expect(button).toHaveAttribute('aria-disabled', 'true');
    button.focus();
    expect(button).toHaveFocus();
    await userEvent.click(button);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  // axe ignore le contraste d'un bouton `aria-disabled` : la règle est vérifiée ici, le rapport
  // réel dans e2e/style.spec.ts.
  it('chargement : pas atténué comme un bouton désactivé, son texte reste lisible', () => {
    const css = withoutComments(read('src/components/ui/Button.module.css'));
    const dimmed = css.match(/[^{}]*(?=\{[^}]*opacity:)/)![0];
    expect(dimmed).toContain("[aria-disabled='true']:not([aria-busy='true'])");
  });
});
