import { Star } from 'lucide-react';
import styles from './Rating.module.css';

/** Cinq étoiles décoratives, remplies à hauteur de `value` arrondie ; le texte voisin dit la note. */
export function Stars({ value, size = 18 }: { value: number; size?: number }) {
  const row = (className: string | undefined) => (
    <span className={className}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Star key={n} size={size} />
      ))}
    </span>
  );
  return (
    <span className={styles.stars} aria-hidden="true">
      {row(styles.empty)}
      <span className={styles.clip} style={{ width: `${(Math.round(value) / 5) * 100}%` }}>
        {row(styles.full)}
      </span>
    </span>
  );
}
