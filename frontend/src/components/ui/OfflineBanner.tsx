import { WifiOff } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import styles from './OfflineBanner.module.css';
import { useOnline } from './useOnline';

/** Bandeau « Hors ligne ». `forceOffline` sert à la démonstration. */
export function OfflineBanner({ forceOffline }: { forceOffline?: boolean }) {
  const { t } = useTranslation();
  const online = useOnline();
  return (
    <div role="status">
      {(forceOffline || !online) && (
        <p className={styles.banner}>
          <WifiOff size={22} />
          <span>{t('ui.offline')}</span>
        </p>
      )}
    </div>
  );
}
