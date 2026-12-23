import { TradeIcon } from '../home/tradeIcons';
import styles from './PublicShop.module.css';

/**
 * Place de la photo de la vitrine, tant que l'API n'en sert aucune : le pictogramme du métier,
 * sur un aplat. Décoratif : ni motif, ni squelette, rien qui laisse croire qu'une photo charge.
 */
export function PhotoSlot({ trade }: { trade?: string | undefined }) {
  return (
    <div className={styles.photo} aria-hidden="true" data-photo-slot="empty">
      <span className={styles.medallion}>
        <TradeIcon code={trade ?? ''} size={56} />
      </span>
    </div>
  );
}
