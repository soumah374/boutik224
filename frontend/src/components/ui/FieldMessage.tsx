import { CircleAlert } from 'lucide-react';
import styles from './Field.module.css';

/** Aide ou erreur sous un champ. L'erreur a son pictogramme et son texte (§3). */
export function FieldMessage({ id, error, hint }: { id: string; error?: string; hint?: string }) {
  if (error) {
    return (
      <p id={id} className={styles.error}>
        <CircleAlert size={20} />
        <span>{error}</span>
      </p>
    );
  }
  return hint ? (
    <p id={id} className={styles.hint}>
      {hint}
    </p>
  ) : null;
}
