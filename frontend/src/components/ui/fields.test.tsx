import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { axe } from 'vitest-axe';
import '../../i18n';
import { OtpInput } from './OtpInput';
import { PhoneField } from './PhoneField';
import { RatingInput } from './RatingInput';
import { TextField } from './TextField';

describe('TextField', () => {
  it('relie libellé et aide au champ', async () => {
    const { container } = render(<TextField label="Nom" hint="Visible par vos clients" />);
    const input = screen.getByRole('textbox', { name: 'Nom' });
    expect(input).toHaveAccessibleDescription('Visible par vos clients');
    expect(input).not.toHaveAttribute('aria-invalid');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('erreur : champ invalide, message avec pictogramme', async () => {
    const { container } = render(<TextField label="Nom" error="Saisissez votre nom." />);
    const input = screen.getByRole('textbox', { name: 'Nom' });
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Saisissez votre nom.');
    expect(container.querySelector('p svg')).not.toBeNull();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('désactivé et chargement', () => {
    render(
      <>
        <TextField label="Nom" disabled />
        <TextField label="Ville" loading />
      </>,
    );
    expect(screen.getByRole('textbox', { name: 'Nom' })).toBeDisabled();
    expect(screen.getByRole('textbox', { name: 'Ville' })).toHaveAttribute('aria-busy', 'true');
    expect(screen.getByRole('status')).toHaveTextContent('Vérification…');
  });
});

describe('PhoneField', () => {
  function Controlled({ onValue }: { onValue: (v: string) => void }) {
    const [value, setValue] = useState('');
    return (
      <PhoneField
        label="Numéro de téléphone"
        value={value}
        onChange={(v) => {
          setValue(v);
          onValue(v);
        }}
      />
    );
  }

  it('annonce l’indicatif +224 et ouvre le clavier numérique', async () => {
    const { container } = render(<Controlled onValue={() => undefined} />);
    const input = screen.getByRole('textbox', { name: 'Numéro de téléphone' });
    expect(input).toHaveAccessibleDescription(/\+224/);
    expect(input).toHaveAttribute('type', 'tel');
    expect(input).toHaveAttribute('inputmode', 'tel');
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each(['+224-622-12-34-56', '(+224) 622 12 34 56', '+224 622 12 34 56'])(
    'taper « %s » ne laisse ni indicatif ni séparateur en tête',
    async (typed) => {
      const onValue = vi.fn();
      render(<Controlled onValue={onValue} />);
      await userEvent.type(screen.getByRole('textbox'), typed);
      expect(onValue).toHaveBeenLastCalledWith(expect.stringMatching(/^622/));
    },
  );

  it('corriger le début d’un numéro garde la place du curseur', async () => {
    render(<Controlled onValue={() => undefined} />);
    const input = screen.getByRole<HTMLInputElement>('textbox');
    await userEvent.type(input, '622 12 34 56');
    await userEvent.type(input, '{Backspace}{Backspace}{Backspace}664', {
      initialSelectionStart: 3,
      initialSelectionEnd: 3,
    });
    expect(input).toHaveValue('664 12 34 56');
  });

  it('numéro étranger : l’indicatif +224 s’efface', async () => {
    render(<Controlled onValue={() => undefined} />);
    const input = screen.getByRole('textbox');
    await userEvent.type(input, '+33 6 12 34 56 78');
    expect(input).toHaveFocus();
    expect(input).toHaveValue('+33 6 12 34 56 78');
    expect(input).not.toHaveAccessibleDescription(/\+224/);
  });

  it.each(['+224 622 12 34 56', '00224622123456', '622123456'])(
    'coller « %s » ne répète pas l’indicatif',
    async (pasted) => {
      const onValue = vi.fn();
      render(<Controlled onValue={onValue} />);
      await userEvent.click(screen.getByRole('textbox'));
      await userEvent.paste(pasted);
      expect((onValue.mock.lastCall![0] as string).replace(/\s/g, '')).toBe('622123456');
    },
  );
});

describe('OtpInput', () => {
  function Controlled({ onComplete }: { onComplete?: (v: string) => void }) {
    const [value, setValue] = useState('');
    return (
      <OtpInput
        label="Code reçu par SMS"
        value={value}
        onChange={setValue}
        onComplete={onComplete}
      />
    );
  }
  const input = () => screen.getByRole<HTMLInputElement>('textbox', { name: 'Code reçu par SMS' });

  it('un seul champ, proposé par le téléphone (one-time-code)', async () => {
    const { container } = render(<Controlled />);
    expect(screen.getAllByRole('textbox')).toHaveLength(1);
    expect(input()).toHaveAttribute('autocomplete', 'one-time-code');
    expect(input()).toHaveAttribute('inputmode', 'numeric');
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each(['048213', '048 213', 'Votre code : 048213.'])(
    'coller « %s » remplit les 6 chiffres une seule fois',
    async (pasted) => {
      const onComplete = vi.fn();
      render(<Controlled onComplete={onComplete} />);
      await userEvent.click(input());
      await userEvent.paste(pasted);
      expect(input()).toHaveValue('048213');
      expect(onComplete).toHaveBeenCalledExactlyOnceWith('048213');
    },
  );

  it('saisie au clavier : ignore les lettres, s’arrête à 6, corrige au retour arrière', async () => {
    render(<Controlled />);
    await userEvent.type(input(), '12a345678');
    expect(input()).toHaveValue('123456');
    await userEvent.keyboard('{Backspace}');
    expect(input()).toHaveValue('12345');
  });

  describe('toucher et corriger', () => {
    async function typed(code: string, onComplete = vi.fn()) {
      const user = userEvent.setup();
      render(<Controlled onComplete={onComplete} />);
      await user.type(input(), code);
      const touchFirstCell = () => user.pointer({ keys: '[TouchA]', target: input(), offset: 0 });
      return { user, onComplete, touchFirstCell };
    }

    it('toucher la première case puis taper ajoute à la fin, jamais au milieu', async () => {
      const { user, touchFirstCell } = await typed('123');
      await touchFirstCell();
      await user.keyboard('4');
      expect(input()).toHaveValue('1234');
      await touchFirstCell();
      await user.keyboard('{Backspace}{Backspace}');
      expect(input()).toHaveValue('12');
    });

    it('code complet : un chiffre de plus est ignoré, aucun chiffre perdu, pas de second envoi', async () => {
      const { user, onComplete, touchFirstCell } = await typed('048213');
      await touchFirstCell();
      await user.keyboard('9');
      expect(input()).toHaveValue('048213');
      await user.type(input(), '7');
      expect(onComplete).toHaveBeenCalledExactlyOnceWith('048213');
    });

    it('curseur déplacé sans toucher : insertion et effacement restent à la fin', async () => {
      await typed('123');
      fireEvent.change(input(), { target: { value: '9123' } });
      expect(input()).toHaveValue('1239');
      fireEvent.change(input(), { target: { value: '139' } });
      expect(input()).toHaveValue('123');
    });

    it('tout sélectionner puis taper remplace le code', async () => {
      const { user } = await typed('123');
      await user.tripleClick(input());
      input().setSelectionRange(0, 3);
      await user.keyboard('7');
      expect(input()).toHaveValue('7');
    });

    it('chiffre ignoré sur un code complet : le champ dit comment corriger', async () => {
      const { user } = await typed('048213');
      const hint = 'Code complet. Effacez pour corriger.';
      expect(screen.queryByText(hint)).not.toBeInTheDocument();
      await user.keyboard('9');
      expect(screen.getByText(hint)).toHaveAttribute('role', 'status');
      expect(input()).toHaveValue('048213');
      await user.keyboard('{Backspace}');
      expect(screen.queryByText(hint)).not.toBeInTheDocument();
    });

    it.each(['1', '2'])('deux chiffres, tout sélectionner puis taper « %s »', async (digit) => {
      const { user } = await typed('12');
      input().setSelectionRange(0, 2);
      await user.keyboard(digit);
      expect(input()).toHaveValue(digit);
    });

    it('curseur déplacé par le navigateur, sans clic ni touche : il revient à la fin', async () => {
      await typed('123');
      input().focus();
      // Doigt ou bouton encore appuyé : React n'émet pas `onSelect`, seul l'écouteur du document agit.
      fireEvent.mouseDown(input());
      input().setSelectionRange(1, 1);
      fireEvent(document, new Event('selectionchange'));
      expect(input().selectionStart).toBe(3);
      expect(input().selectionEnd).toBe(3);
    });

    it('coller un code sur un code complet le remplace', async () => {
      const { user, onComplete } = await typed('048213');
      await user.paste('999 111');
      expect(input()).toHaveValue('999111');
      expect(onComplete).toHaveBeenLastCalledWith('999111');
    });
  });

  it('coller le SMS entier prend le code, pas les chiffres de « Boutik224 »', async () => {
    const onComplete = vi.fn();
    render(<Controlled onComplete={onComplete} />);
    await userEvent.click(input());
    await userEvent.paste('Boutik224 : votre code est 048213.');
    expect(input()).toHaveValue('048213');
    expect(onComplete).toHaveBeenCalledExactlyOnceWith('048213');
  });

  it('coller des chiffres sans code reconnaissable ne devine rien', async () => {
    const onComplete = vi.fn();
    render(<Controlled onComplete={onComplete} />);
    await userEvent.click(input());
    await userEvent.paste('Appelez le 622 12 34 56 78');
    expect(input()).toHaveValue('');
    expect(onComplete).not.toHaveBeenCalled();
  });

  it.each([
    ['à la suite de chiffres déjà saisis', '12048213'],
    ['à la place de la saisie', '048213'],
  ])('remplissage automatique du SMS %s : le code proposé, entier', (_name, filled) => {
    const onComplete = vi.fn();
    render(<Controlled onComplete={onComplete} />);
    fireEvent.change(input(), { target: { value: '12' } });
    fireEvent.change(input(), { target: { value: filled } });
    expect(input()).toHaveValue('048213');
    expect(onComplete).toHaveBeenCalledExactlyOnceWith('048213');
  });

  it('pendant la vérification, le code ne change pas', async () => {
    const onChange = vi.fn();
    render(<OtpInput label="Code reçu par SMS" value="048213" onChange={onChange} loading />);
    await userEvent.type(input(), '{Backspace}');
    expect(onChange).not.toHaveBeenCalled();
  });

  it('erreur et désactivé', () => {
    render(
      <OtpInput
        label="Code"
        value=""
        onChange={() => undefined}
        error="Code incorrect."
        disabled
      />,
    );
    expect(screen.getByRole('textbox')).toBeDisabled();
    expect(screen.getByRole('textbox')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByRole('textbox')).toHaveAccessibleDescription('Code incorrect.');
  });
});

describe('RatingInput', () => {
  function Controlled({ error, disabled }: { error?: string; disabled?: boolean }) {
    const [value, setValue] = useState<number | null>(null);
    return (
      <RatingInput
        legend="Votre note"
        value={value}
        onChange={setValue}
        error={error}
        disabled={disabled}
      />
    );
  }

  it('cinq choix nommés, utilisables au clavier', async () => {
    const { container } = render(<Controlled />);
    expect(screen.getByRole('group', { name: 'Votre note' })).toBeInTheDocument();
    expect(screen.getAllByRole('radio')).toHaveLength(5);
    await userEvent.click(screen.getByRole('radio', { name: '3 étoiles sur 5' }));
    await userEvent.keyboard('{ArrowRight}');
    expect(screen.getByRole('radio', { name: '4 étoiles sur 5' })).toBeChecked();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('erreur et désactivé', () => {
    render(<Controlled error="Choisissez une note." disabled />);
    expect(screen.getByRole('group')).toHaveAccessibleDescription('Choisissez une note.');
    expect(screen.getAllByRole('radio')[0]).toBeDisabled();
  });
});

describe('erreurs de champ annoncées', () => {
  it.each([
    ['TextField', (error?: string) => <TextField label="Nom" error={error} />],
    [
      'OtpInput',
      (error?: string) => (
        <OtpInput label="Code" value="" onChange={() => undefined} error={error} />
      ),
    ],
    [
      'RatingInput',
      (error?: string) => (
        <RatingInput legend="Note" value={null} onChange={() => undefined} error={error} />
      ),
    ],
  ])('%s : la zone d’annonce existe avant l’erreur', (_name, field) => {
    const { container, rerender } = render(field());
    const region = container.querySelector('[aria-live="polite"]');
    expect(region).toBeEmptyDOMElement();
    rerender(field('Refusé par le serveur.'));
    expect(container.querySelector('[aria-live="polite"]')).toBe(region);
    expect(region).toHaveTextContent('Refusé par le serveur.');
  });
});
