import { User } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import { BRAND_NAME } from '../../config/brand';
import { Motif } from '../ui/Motif';
import styles from './AppShell.module.css';
import { Logo } from './Logo';
import { ThemeToggle } from './ThemeToggle';

/**
 * Marque, navigation (grand écran), thème et profil. `band` : la bande de motif, sur l'accueil
 * seulement et tant que l'écran n'en montre pas d'autre.
 */
export function AppHeader({ band, children }: { band: boolean; children?: ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  return (
    <header className={styles.header}>
      <div className={styles.sign}>
        <Link className={styles.brand} to="/">
          <Logo />
          {BRAND_NAME}
        </Link>
        {children}
        <div className={styles.tools}>
          <ThemeToggle />
          {/* Absent de la maquette : la place la plus discrète, un pictogramme seul. */}
          <Link
            className={styles.profile}
            to="/profil"
            title={t('nav.profile')}
            aria-current={pathname === '/profil' ? 'page' : undefined}
          >
            <User size={22} />
            <span className="sr-only">{t('nav.profile')}</span>
          </Link>
        </div>
      </div>
      {band && <Motif frame />}
    </header>
  );
}
