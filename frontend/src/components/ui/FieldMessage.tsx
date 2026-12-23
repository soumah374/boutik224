import { CircleAlert } from 'lucide-react';
import styles from './Field.module.css';

interface Props {
  id: string;
  error?: string;
  hint?: string;
  /** Faux quand un parent `role="alert"` annonce déjà le message. */
  announce?: boolean;
}

/**
 * Aide ou erreur sous un champ. L'erreur a son pictogramme et son texte (§3) ; sa zone d'annonce
 * est en place avant elle, pour qu'un refus du serveur soit lu même si le champ a déjà le focus.
 */
export function FieldMessage({ id, error, hint, announce = true }: Props) {
  return (
    <>
      <div className={styles.live} aria-live={announce ? 'polite' : undefined}>
        {error && (
          <p id={id} className={styles.error}>
            <CircleAlert size={20} />
            <span>{error}</span>
          </p>
        )}
      </div>
      {!error && hint && (
        <p id={id} className={styles.hint}>
          {hint}
        </p>
      )}
    </>
  );
}
