import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useProfile } from '../profile/profileApi';
import styles from './Admin.module.css';
import { AdminRefused } from './AdminRefused';
import './adminTexts';

/** Les écrans d'administration ; en ajouter un : une entrée ici et une route. */
const SECTIONS = [{ to: '/administration', label: 'admin.sections.dashboard' }];

/** Attente, panne ou hors ligne : l'écran demandé n'est pas là, la page reste nommée. */
function Unready({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  useDocumentTitle(t('admin.nav'));
  return (
    <>
      <h1>{t('admin.nav')}</h1>
      {children}
    </>
  );
}

/**
 * Cadre commun de l'administration. Le rôle décide de ce qui est montré ; le serveur reste juge de
 * ce qui est donné.
 */
export default function AdminLayout() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const profile = useProfile();
  const online = useOnline();
  // « /administration/ » désigne la même section.
  const current = pathname.replace(/\/+$/, '');

  let content;
  if (profile.data?.role === 'admin') {
    content = (
      <>
        <nav aria-label={t('admin.nav')}>
          <ul className={styles.sectionLinks}>
            {SECTIONS.map(({ to, label }) => (
              <li key={to}>
                <Link to={to} aria-current={current === to ? 'page' : undefined}>
                  {t(label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <Outlet />
      </>
    );
  } else if (profile.data) {
    content = <AdminRefused reason="reserved" />;
  } else if (!online) {
    content = (
      <Unready>
        <p role="status">{t('common.needsNetwork')}</p>
      </Unready>
    );
  } else if (profile.isError) {
    content = (
      <Unready>
        <div className={styles.state}>
          <p role="alert">{messageFor(profile.error)}</p>
          <RetryButton error={profile.error} onRetry={() => void profile.refetch()} />
        </div>
      </Unready>
    );
  } else {
    content = (
      <Unready>
        <div role="status" aria-label={t('common.loading')} aria-busy="true" className="skeleton" />
      </Unready>
    );
  }
  return <main className={styles.page}>{content}</main>;
}
