import { useTranslation } from 'react-i18next';
import styles from './Rating.module.css';
import { Stars } from './Stars';

const format = new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 1 });

interface Props {
  value: number | null;
  count?: number;
  /** Sans étoiles, la note reste écrite (listes). */
  stars?: boolean;
}

export function Rating({ value, count, stars = true }: Props) {
  const { t } = useTranslation();
  if (value === null) return <span className={styles.none}>{t('ui.rating.none')}</span>;
  return (
    <span className={styles.rating} data-rating>
      {stars && <Stars value={value} />}
      <span className={styles.value}>{t('ui.rating.value', { value: format.format(value) })}</span>
      {count !== undefined && (
        <span className={styles.count}>{`(${t('ui.rating.count', { count })})`}</span>
      )}
    </span>
  );
}
