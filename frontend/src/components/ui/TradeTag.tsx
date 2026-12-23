import { Check } from 'lucide-react';
import { cx } from './cx';
import { TradePictogram, type TradeKind } from './TradePictogram';
import styles from './TradeTag.module.css';

interface Props {
  trade: TradeKind;
  label: string;
  /** Avec `onToggle`, l'étiquette devient un choix (accueil, filtres). */
  selected?: boolean;
  onToggle?: () => void;
  disabled?: boolean;
}

export function TradeTag({ trade, label, selected = false, onToggle, disabled }: Props) {
  const content = (
    <>
      <TradePictogram trade={trade} size={onToggle ? 24 : 18} />
      <span>{label}</span>
    </>
  );
  if (!onToggle) return <span className={styles.tag}>{content}</span>;
  return (
    <button
      type="button"
      className={cx(styles.tag, styles.choice)}
      aria-pressed={selected}
      disabled={disabled}
      onClick={onToggle}
    >
      {content}
      {selected && <Check size={18} />}
    </button>
  );
}
