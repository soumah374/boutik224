import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Trash2 } from 'lucide-react';
import { useState } from 'react';
import { axe } from 'vitest-axe';
import '../../i18n';
import { ConfirmDialog } from './ConfirmDialog';
import { FilterSheet } from './FilterSheet';

function Sheet({ onApply, onReset }: { onApply?: () => void; onReset?: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Filtrer
      </button>
      <FilterSheet
        open={open}
        onClose={() => setOpen(false)}
        onApply={() => {
          onApply?.();
          setOpen(false);
        }}
        onReset={() => onReset?.()}
      >
        <label htmlFor="commune">Commune</label>
        <select id="commune">
          <option>Matoto</option>
        </select>
      </FilterSheet>
    </>
  );
}

function Confirm({
  onConfirm,
  ...rest
}: {
  onConfirm?: () => void;
  loading?: boolean;
  error?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Retirer
      </button>
      <ConfirmDialog
        open={open}
        title="Retirer l’annonce ?"
        description="Vos clients ne la verront plus."
        confirmLabel="Oui, retirer"
        confirmIcon={Trash2}
        danger
        onConfirm={() => onConfirm?.()}
        onCancel={() => setOpen(false)}
        {...rest}
      />
    </>
  );
}

/** Tabule assez pour faire plusieurs fois le tour : le focus ne doit jamais sortir. */
async function tabStaysInside(dialog: HTMLElement) {
  for (let i = 0; i < 8; i++) {
    await userEvent.tab();
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
  }
  for (let i = 0; i < 8; i++) {
    await userEvent.tab({ shift: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
  }
}

describe('FilterSheet', () => {
  const open = () => userEvent.click(screen.getByRole('button', { name: 'Filtrer' }));

  it('fermé : absent', () => {
    render(<Sheet />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('ouvert : fenêtre nommée, focus à l’intérieur et piégé', async () => {
    render(<Sheet />);
    await open();
    const dialog = screen.getByRole('dialog', { name: 'Filtres' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await tabStaysInside(dialog);
    expect(
      await axe(document.body, { rules: { region: { enabled: false } } }),
    ).toHaveNoViolations();
  });

  it.each(['Échap', 'bouton Fermer'])(
    'fermeture par %s : focus rendu au déclencheur',
    async (how) => {
      render(<Sheet />);
      await open();
      if (how === 'Échap') await userEvent.keyboard('{Escape}');
      else await userEvent.click(screen.getByRole('button', { name: 'Fermer' }));
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Filtrer' })).toHaveFocus();
    },
  );

  it('appliquer et effacer', async () => {
    const onApply = vi.fn();
    const onReset = vi.fn();
    render(<Sheet onApply={onApply} onReset={onReset} />);
    await open();
    await userEvent.click(screen.getByRole('button', { name: 'Effacer' }));
    await userEvent.click(screen.getByRole('button', { name: 'Voir les résultats' }));
    expect(onReset).toHaveBeenCalledTimes(1);
    expect(onApply).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: 'Filtrer' })).toHaveFocus();
  });
});

describe('ConfirmDialog', () => {
  const open = () => userEvent.click(screen.getByRole('button', { name: 'Retirer' }));

  it('alerte nommée et décrite, focus sur « Annuler », piégé', async () => {
    render(<Confirm />);
    await open();
    const dialog = screen.getByRole('alertdialog', { name: 'Retirer l’annonce ?' });
    expect(dialog).toHaveAccessibleDescription('Vos clients ne la verront plus.');
    expect(screen.getByRole('button', { name: 'Annuler' })).toHaveFocus();
    await tabStaysInside(dialog);
    expect(
      await axe(document.body, { rules: { region: { enabled: false } } }),
    ).toHaveNoViolations();
  });

  it('Échap annule et rend le focus, sans confirmer', async () => {
    const onConfirm = vi.fn();
    render(<Confirm onConfirm={onConfirm} />);
    await open();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retirer' })).toHaveFocus();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('confirme', async () => {
    const onConfirm = vi.fn();
    render(<Confirm onConfirm={onConfirm} />);
    await open();
    await userEvent.click(screen.getByRole('button', { name: 'Oui, retirer' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it('pendant l’envoi : ni Échap ni second envoi', async () => {
    const onConfirm = vi.fn();
    render(<Confirm loading onConfirm={onConfirm} />);
    await open();
    await userEvent.keyboard('{Escape}');
    expect(screen.getByRole('alertdialog')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'En cours…' }));
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('erreur annoncée', async () => {
    render(<Confirm error="Pas de connexion." />);
    await open();
    expect(screen.getByRole('alert')).toHaveTextContent('Pas de connexion.');
  });
});

describe('arrière-plan des fenêtres', () => {
  it.each([
    ['Filtrer', <Sheet key="s" />],
    ['Retirer', <Confirm key="c" />],
  ])('« %s » : inerte tant que la fenêtre est ouverte', async (trigger, element) => {
    const { container } = render(element);
    await userEvent.click(screen.getByRole('button', { name: trigger }));
    expect(container).toHaveAttribute('inert');
    await userEvent.keyboard('{Escape}');
    expect(container).not.toHaveAttribute('inert');
    expect(screen.getByRole('button', { name: trigger })).toHaveFocus();
  });

  it('un élément déjà inerte avant la fenêtre le reste après sa fermeture', async () => {
    const already = document.body.appendChild(document.createElement('div'));
    already.setAttribute('inert', '');
    render(<Confirm />);
    await userEvent.click(screen.getByRole('button', { name: 'Retirer' }));
    await userEvent.keyboard('{Escape}');
    expect(already).toHaveAttribute('inert');
    already.remove();
  });
});
