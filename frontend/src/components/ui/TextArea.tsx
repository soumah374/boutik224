import { forwardRef, useId, type TextareaHTMLAttributes } from 'react';
import { cx } from './cx';
import styles from './Field.module.css';
import { FieldMessage } from './FieldMessage';

interface Props extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  hint?: string;
  error?: string;
  /** Voir `FieldMessage`. */
  announce?: 'polite' | 'alert' | false;
}

/** Texte sur plusieurs lignes, à l'apparence de `TextField`. */
export const TextArea = forwardRef<HTMLTextAreaElement, Props>(function TextArea(
  { label, hint, error, announce, id, rows = 4, ...rest },
  ref,
) {
  const generated = useId();
  const fieldId = id ?? generated;
  const messageId = `${fieldId}-message`;
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={fieldId}>
        {label}
      </label>
      <div className={cx(styles.box, error && styles.invalid)}>
        <textarea
          {...rest}
          ref={ref}
          id={fieldId}
          rows={rows}
          className={cx(styles.input, styles.area)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error || hint ? messageId : undefined}
        />
      </div>
      <FieldMessage id={messageId} error={error} hint={hint} announce={announce} />
    </div>
  );
});
