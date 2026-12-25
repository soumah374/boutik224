import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import styles from './PageLoading.module.css';

/** En deçà, la page arrive assez vite : rien ne clignote. */
const SHOW_AFTER_MS = 150;

/**
 * La page demandée n'est pas encore là, la précédente reste affichée : une barre en haut de l'écran,
 * hors du flux, et une annonce unique aux lecteurs d'écran.
 */
export function PageLoading({ pending }: { pending: boolean }) {
  const { t } = useTranslation();
  const [late, setLate] = useState(false);
  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(() => setLate(true), SHOW_AFTER_MS);
    return () => {
      clearTimeout(timer);
      setLate(false);
    };
  }, [pending]);

  // La zone reste en place : un lecteur d'écran n'annonce que ce qui change dans une zone connue.
  return (
    <div aria-live="polite">
      {pending && late && (
        <div className={styles.bar} data-page-loading="">
          <span className="sr-only">{t('common.openingPage')}</span>
        </div>
      )}
    </div>
  );
}
