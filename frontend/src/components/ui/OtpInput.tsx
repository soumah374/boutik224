import { LoaderCircle } from 'lucide-react';
import { useId, type ChangeEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { cx } from './cx';
import field from './Field.module.css';
import { FieldMessage } from './FieldMessage';
import styles from './OtpInput.module.css';

const LENGTH = 6;

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** Appelé quand le sixième chiffre vient d'être saisi ou collé. */
  onComplete?: (value: string) => void;
  hint?: string;
  error?: string;
  disabled?: boolean;
  loading?: boolean;
}

/**
 * Un seul vrai champ, posé sur six cases dessinées : collage, saisie automatique du SMS et
 * lecteurs d'écran fonctionnent comme avec n'importe quel champ.
 */
export function OtpInput({
  label,
  value,
  onChange,
  onComplete,
  hint,
  error,
  disabled,
  loading,
}: Props) {
  const { t } = useTranslation();
  const id = useId();
  const messageId = `${id}-message`;
  const change = (event: ChangeEvent<HTMLInputElement>) => {
    // Pas de maxLength : il tronquerait « 048 213 » avant le retrait des espaces.
    const next = event.target.value.replace(/\D/g, '').slice(0, LENGTH);
    if (next === value) return;
    onChange(next);
    if (next.length === LENGTH) onComplete?.(next);
  };
  return (
    <div className={field.field}>
      <label className={field.label} htmlFor={id}>
        {label}
      </label>
      <div className={styles.wrapper}>
        <input
          id={id}
          className={styles.input}
          value={value}
          onChange={change}
          inputMode="numeric"
          autoComplete="one-time-code"
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-busy={loading || undefined}
          aria-describedby={error || hint ? messageId : undefined}
        />
        <span className={styles.cells} aria-hidden="true">
          {Array.from({ length: LENGTH }, (_, i) => (
            <span
              key={i}
              className={cx(
                styles.cell,
                i === Math.min(value.length, LENGTH - 1) && styles.current,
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
      <FieldMessage id={messageId} error={error} hint={hint} />
    </div>
  );
}
