import { LoaderCircle } from 'lucide-react';
import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { cx } from './cx';
import styles from './Field.module.css';
import { FieldMessage } from './FieldMessage';

export interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'prefix'> {
  label: string;
  hint?: string;
  error?: string;
  loading?: boolean;
  /** Élément affiché avant la saisie (indicatif), lu avec la description du champ. */
  prefix?: ReactNode;
  prefixLabel?: string;
}

export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, error, loading, prefix, prefixLabel, id, className, ...rest },
  ref,
) {
  const { t } = useTranslation();
  const generated = useId();
  const inputId = id ?? generated;
  const messageId = `${inputId}-message`;
  const prefixId = `${inputId}-prefix`;
  const describedBy = cx(prefix ? prefixId : null, (error || hint) && messageId);
  return (
    <div className={cx(styles.field, className)}>
      <label className={styles.label} htmlFor={inputId}>
        {label}
      </label>
      {/* Raccourci tactile : l'indicatif et le cadre mènent à la saisie (déjà au clavier). */}
      {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions */}
      <div
        className={cx(styles.box, error && styles.invalid)}
        onClick={(e) => e.currentTarget.querySelector('input')?.focus()}
      >
        {prefix && (
          <span className={styles.prefix}>
            <span aria-hidden="true">{prefix}</span>
            <span id={prefixId} className="sr-only">
              {prefixLabel}
            </span>
          </span>
        )}
        <input
          {...rest}
          ref={ref}
          id={inputId}
          className={styles.input}
          aria-invalid={error ? true : undefined}
          aria-busy={loading || undefined}
          aria-describedby={describedBy || undefined}
        />
        {loading && <LoaderCircle className={styles.spin} size={22} />}
      </div>
      {loading && (
        <span role="status" className="sr-only">
          {t('ui.checking')}
        </span>
      )}
      <FieldMessage id={messageId} error={error} hint={hint} />
    </div>
  );
});
