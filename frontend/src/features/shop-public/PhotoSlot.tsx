import { Motif } from '../../components/ui/Motif';
import { TradeIcon } from '../home/tradeIcons';
import styles from './PublicShop.module.css';

/**
 * Place de la photo de la vitrine, tant que l'API n'en sert aucune : le motif et le pictogramme du
 * métier. Décoratif : ni image, ni squelette, rien qui laisse croire qu'une photo charge.
 */
export function PhotoSlot({ trade }: { trade?: string | undefined }) {
  return (
    <div className={styles.photo} aria-hidden="true" data-photo-slot="empty">
      <Motif variant="fill" />
      <span className={styles.medallion}>
        <TradeIcon code={trade ?? ''} size={30} />
      </span>
    </div>
  );
}
