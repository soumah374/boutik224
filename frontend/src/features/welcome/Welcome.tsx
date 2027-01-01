import { Clock, QrCode, Search, Store } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { BRAND_NAME } from '../../config/brand';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import styles from './Welcome.module.css';

/** Demande à l'accueil d'annoncer son titre : la personne vient de fermer cet écran. */
export const FROM_WELCOME = { fromWelcome: true };

/**
 * Un seul écran : ce qu'est la marque, ce qu'on peut faire aujourd'hui, deux chemins. Ce sont des
 * liens : choisir n'écrit rien et ne change aucun rôle.
 */
export default function Welcome() {
  const { t } = useTranslation();
  const { welcome } = useServices();
  const title = useRef<HTMLHeadingElement>(null);
  useDocumentTitle(t('welcome.document'));

  useEffect(() => {
    welcome.done();
    title.current?.focus();
    return () => {
      // L'élément touché a disparu avec l'écran : le focus revient au contenu, pas nulle part.
      if (document.activeElement === document.body) document.getElementById('contenu')?.focus();
    };
  }, [welcome]);

  return (
    <main className={styles.welcome}>
      <div className={styles.head}>
        <h1 ref={title} tabIndex={-1}>
          {t('welcome.title', { brand: BRAND_NAME })}
        </h1>
        <Link className={styles.skip} to="/" replace state={FROM_WELCOME}>
          {t('welcome.skip')}
        </Link>
      </div>
      <p className={styles.lead}>{t('welcome.lead')}</p>
      <ul className={styles.list} aria-label={t('welcome.today')}>
        <li>
          <QrCode size={24} />
          {t('welcome.open')}
        </li>
        <li>
          <Store size={24} />
          {t('welcome.prepare')}
        </li>
      </ul>
      <p className={styles.soon}>
        <Clock size={24} />
        {t('welcome.soon')}
      </p>
      <div className={styles.choices}>
        <ButtonLink icon={Search} to="/" replace state={FROM_WELCOME}>
          {t('welcome.seek')}
        </ButtonLink>
        <ButtonLink variant="secondary" icon={Store} to="/vitrine/nouvelle">
          {t('welcome.present')}
        </ButtonLink>
      </div>
      <p className={styles.note}>{t('welcome.free')}</p>
    </main>
  );
}
