import { WifiOff } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import styles from './OfflineBanner.module.css';
import { useOnline } from './useOnline';

/**
 * Bandeau « Hors ligne ». `forceOffline` sert à la démonstration. `global` : bandeau permanent de la
 * coquille, annoncé sans ajouter à chaque écran une seconde zone de statut.
 */
export function OfflineBanner({
  forceOffline,
  global,
}: {
  forceOffline?: boolean;
  global?: boolean;
}) {
  const { t } = useTranslation();
  const online = useOnline();
  return (
    <div role={global ? undefined : 'status'} aria-live={global ? 'polite' : undefined}>
      {(forceOffline || !online) && (
        <p className={styles.banner}>
          <WifiOff size={22} />
          <span>{t('ui.offline')}</span>
        </p>
      )}
    </div>
  );
}
