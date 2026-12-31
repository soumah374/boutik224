import { ArrowDown, ArrowUp, Minus } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import styles from './Admin.module.css';
import { formatRate, type Change } from './figures';

const ARROWS = { up: ArrowUp, down: ArrowDown, same: Minus };

/**
 * Le sens est dit par les mots et la flèche, jamais par une couleur : une hausse n'est pas toujours
 * une bonne nouvelle (remboursements, coût des SMS).
 */
export function Trend({ change, difference }: { change: Change | null; difference?: string }) {
  const { t } = useTranslation();
  if (!change) return <p className={styles.trend}>{t('admin.dashboard.noTrend')}</p>;
  const { direction, percent } = change;
  const Arrow = ARROWS[direction];
  let amount = difference;
  if (amount === undefined && percent !== null) {
    // Sous 0,05 %, l'arrondi à une décimale écrirait « 0 % » à côté d'une hausse.
    amount =
      Math.abs(percent) < 0.05
        ? t('admin.dashboard.underTenth')
        : formatRate(Math.abs(percent) / 100);
  }
  let text;
  if (direction === 'same') text = t('admin.dashboard.same');
  else if (amount === undefined) text = t(`admin.dashboard.${direction}Only`);
  else text = t(`admin.dashboard.${direction}`, { value: amount });
  return (
    <p className={styles.trend}>
      <Arrow size={20} />
      <span>{text}</span>
    </p>
  );
}

/** Un indicateur : titre, valeur, valeur précédente, puis ce qui les éclaire. */
export function Metric({
  label,
  value,
  previous,
  level: Heading = 'h3',
  children,
}: {
  label: string;
  value: string;
  previous?: string;
  level?: 'h3' | 'h4';
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <li className={styles.metric}>
      <Heading>{label}</Heading>
      <p className={styles.value}>{value}</p>
      {previous !== undefined && (
        <p className={styles.previous}>{t('admin.dashboard.previous', { value: previous })}</p>
      )}
      {children}
    </li>
  );
}

export function Help({
  topic,
}: {
  topic: 'signups' | 'activePros' | 'retention' | 'collected' | 'smsCost';
}) {
  const { t } = useTranslation();
  return (
    <details className={styles.help}>
      <summary>{t(`admin.dashboard.help.${topic}.question`)}</summary>
      <p>{t(`admin.dashboard.help.${topic}.answer`)}</p>
    </details>
  );
}
