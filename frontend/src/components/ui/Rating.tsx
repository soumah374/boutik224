import { useTranslation } from 'react-i18next';
import styles from './Rating.module.css';
import { Stars } from './Stars';

const format = new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 1 });

export function Rating({ value, count }: { value: number | null; count?: number }) {
  const { t } = useTranslation();
  if (value === null) return <span className={styles.none}>{t('ui.rating.none')}</span>;
  return (
    <span className={styles.rating}>
      <Stars value={value} />
      <span className={styles.value}>{t('ui.rating.value', { value: format.format(value) })}</span>
      {count !== undefined && (
        <span className={styles.count}>{t('ui.rating.count', { count })}</span>
      )}
    </span>
  );
}
