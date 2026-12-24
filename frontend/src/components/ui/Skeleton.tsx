import { useTranslation } from 'react-i18next';
import styles from './Skeleton.module.css';

export function Skeleton({ lines = 3, label }: { lines?: number; label?: string }) {
  const { t } = useTranslation();
  return (
    <div role="status" aria-label={label ?? t('ui.loading')} className={styles.skeleton}>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} aria-hidden="true" className={styles.line} />
      ))}
    </div>
  );
}
