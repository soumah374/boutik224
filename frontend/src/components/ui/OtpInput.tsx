import { LoaderCircle } from 'lucide-react';
import {
  forwardRef,
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
  type ChangeEvent,
  type ClipboardEvent,
} from 'react';
import { useTranslation } from 'react-i18next';
import { cx } from './cx';
import field from './Field.module.css';
import { FieldMessage } from './FieldMessage';
import { CODE_LENGTH, nextCode, pastedCode } from './otpValue';
import styles from './OtpInput.module.css';

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** Appelé quand le sixième chiffre vient d'être saisi ou collé. */
  onComplete?: (value: string) => void;
  hint?: string;
  error?: string;
  /** Annonce de l'erreur : `alert` quand elle répond à un envoi. */
  announce?: 'polite' | 'alert';
  /** Texte de la page qui décrit aussi le champ. */
  describedBy?: string;
  disabled?: boolean;
  loading?: boolean;
}

/**
 * Le curseur du vrai champ est invisible : on le ramène à la fin, là où les cases montrent la
 * saisie. Seule une sélection de tout le code est gardée, pour le remplacer.
 */
function caretToEnd(input: HTMLInputElement, keepFullSelection = true) {
  const end = input.value.length;
  const { selectionStart, selectionEnd } = input;
  if (keepFullSelection && selectionStart === 0 && selectionEnd === end) return;
  if (selectionStart !== end || selectionEnd !== end) input.setSelectionRange(end, end);
}

/**
 * Un seul vrai champ, posé sur six cases dessinées : collage, saisie automatique du SMS et
 * lecteurs d'écran fonctionnent comme avec n'importe quel champ.
 */
export const OtpInput = forwardRef<HTMLInputElement, Props>(function OtpInput(
  { label, value, onChange, onComplete, hint, error, announce, describedBy, disabled, loading },
  outerRef,
) {
  const { t } = useTranslation();
  const id = useId();
  const messageId = `${id}-message`;
  const ref = useRef<HTMLInputElement>(null);
  useImperativeHandle(outerRef, () => ref.current!, []);

  // Déplacements du curseur sans clic ni touche (poignée tactile, menu du navigateur).
  useEffect(() => {
    const follow = () => {
      if (ref.current && document.activeElement === ref.current) caretToEnd(ref.current);
    };
    document.addEventListener('selectionchange', follow);
    return () => document.removeEventListener('selectionchange', follow);
  }, []);

  // Code complet pour lequel un chiffre vient d'être ignoré.
  const [fullAt, setFullAt] = useState<string>();
  const complete = value.length === CODE_LENGTH;

  const commit = (next: string) => {
    if (next === value) return;
    onChange(next);
    if (next.length === CODE_LENGTH) onComplete?.(next);
  };
  const change = (event: ChangeEvent<HTMLInputElement>) => {
    const raw = event.target.value;
    const inserted = (event.nativeEvent as Partial<InputEvent>).inputType?.startsWith('insert');
    const next = nextCode(value, raw, inserted);
    setFullAt(complete && next === value && raw.length > value.length ? value : undefined);
    commit(next);
  };
  const paste = (event: ClipboardEvent<HTMLInputElement>) => {
    if (loading) return;
    const code = pastedCode(event.clipboardData.getData('text'));
    if (code === null) return;
    // Un code entier remplace la saisie ; une suite trop longue et sans code est ignorée.
    event.preventDefault();
    if (code) commit(code);
  };

  return (
    <div className={field.field}>
      <label className={field.label} htmlFor={id}>
        {label}
      </label>
      <div className={styles.wrapper}>
        <input
          ref={ref}
          id={id}
          className={styles.input}
          value={value}
          onChange={change}
          onPaste={paste}
          onClick={(e) => caretToEnd(e.currentTarget, false)}
          onFocus={(e) => caretToEnd(e.currentTarget)}
          onKeyDown={(e) => {
            // Ctrl+A et ses voisins restent au navigateur.
            if (!e.ctrlKey && !e.metaKey) caretToEnd(e.currentTarget);
          }}
          onKeyUp={(e) => caretToEnd(e.currentTarget)}
          onSelect={(e) => caretToEnd(e.currentTarget)}
          inputMode="numeric"
          autoComplete="one-time-code"
          disabled={disabled}
          // Pendant la vérification, le code envoyé reste celui que l'on voit.
          readOnly={loading}
          aria-invalid={error ? true : undefined}
          aria-busy={loading || undefined}
          aria-describedby={cx(describedBy, (error || hint) && messageId) || undefined}
        />
        <span className={styles.cells} aria-hidden="true">
          {Array.from({ length: CODE_LENGTH }, (_, i) => (
            <span
              key={i}
              className={cx(
                styles.cell,
                // Code complet : aucune case n'attend de chiffre.
                i === value.length && styles.current,
              )}
            >
              {value[i]}
            </span>
          ))}
        </span>
      </div>
      {loading && (
        <span role="status" className={styles.loading}>
          <LoaderCircle className={field.spin} size={20} />
          {t('ui.checking')}
        </span>
      )}
      <p role="status" className={styles.full}>
        {fullAt === value ? t('ui.otp.full') : ''}
      </p>
      <FieldMessage id={messageId} error={error} hint={hint} announce={announce} />
    </div>
  );
});
