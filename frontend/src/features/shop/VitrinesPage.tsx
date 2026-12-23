import { House, LogIn } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, Navigate } from 'react-router-dom';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useSession } from '../auth/useSession';
import styles from './VitrinesPage.module.css';

/**
 * Destination publique de « Vitrine » hors démonstration : sans recherche (BE-030), on ne liste
 * rien ; on dit comment ouvrir une vitrine, et où gérer la sienne.
 */
export default function VitrinesPage() {
  const { t } = useTranslation();
  const { isAuthenticated } = useSession();
  useDocumentTitle(t('vitrines.title'));
  if (isAuthenticated) return <Navigate to="/vitrine" replace />;
  return (
    <main className={styles.page}>
      <h1>{t('vitrines.title')}</h1>
      <p>{t('vitrines.how')}</p>
      <h2>{t('vitrines.mine')}</h2>
      <Link
        className={cx(button.button, button.secondary, styles.action)}
        to="/connexion"
        state={{ from: '/vitrine' }}
      >
        <LogIn size={22} />
        <span>{t('vitrines.signIn')}</span>
      </Link>
      <Link className={cx(button.button, button.quiet, styles.action)} to="/">
        <House size={22} />
        <span>{t('soon.home')}</span>
      </Link>
    </main>
  );
}
