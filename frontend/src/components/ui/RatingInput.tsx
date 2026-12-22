import { Star } from 'lucide-react';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { cx } from './cx';
import { FieldMessage } from './FieldMessage';
import styles from './Rating.module.css';

interface Props {
  legend: string;
  value: number | null;
  onChange: (value: number) => void;
  error?: string;
  disabled?: boolean;
}

/** Choix d'une note : des boutons radio natifs, donc utilisables au clavier. */
export function RatingInput({ legend, value, onChange, error, disabled }: Props) {
  const { t } = useTranslation();
  const id = useId();
  const messageId = `${id}-message`;
  return (
    <fieldset
      className={styles.input}
      disabled={disabled}
      aria-describedby={error ? messageId : undefined}
    >
      <legend className={styles.legend}>{legend}</legend>
      <div className={styles.choices}>
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className={cx(styles.choice, value !== null && n <= value && styles.on)}>
            <input
              type="radio"
              className={styles.radio}
              name={id}
              value={n}
              checked={value === n}
              onChange={() => onChange(n)}
              aria-label={t('ui.rating.choice', { count: n })}
            />
            <Star size={32} />
          </label>
        ))}
      </div>
      {value !== null && <span className={styles.value}>{t('ui.rating.value', { value })}</span>}
      <FieldMessage id={messageId} error={error} />
    </fieldset>
  );
}
