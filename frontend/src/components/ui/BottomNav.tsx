import type { LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import styles from './BottomNav.module.css';

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
}

/**
 * Navigation principale : barre basse sur téléphone (pictogramme et mot), ligne de mots dans
 * l'en-tête sur grand écran (`variant="top"`). La page courante a un fond sable et le gras.
 */
export function BottomNav({
  items,
  current,
  variant = 'bottom',
}: {
  items: NavItem[];
  current?: string;
  variant?: 'bottom' | 'top';
}) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const active = current ?? pathname;
  return (
    <nav aria-label={t('ui.nav.main')} className={styles[variant]}>
      <ul className={styles.list}>
        {items.map(({ to, label, icon: Icon }) => (
          <li key={to} className={styles.item}>
            <Link to={to} className={styles.link} aria-current={active === to ? 'page' : undefined}>
              {variant === 'bottom' && <Icon size={22} />}
              <span>{label}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
