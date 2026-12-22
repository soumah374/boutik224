import type { LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import styles from './BottomNav.module.css';

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
}

/** Barre de navigation basse. La page courante est marquée par un trait et le gras. */
export function BottomNav({ items, current }: { items: NavItem[]; current?: string }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const active = current ?? pathname;
  return (
    <nav aria-label={t('ui.nav.main')} className={styles.nav}>
      <ul className={styles.list}>
        {items.map(({ to, label, icon: Icon }) => (
          <li key={to} className={styles.item}>
            <Link to={to} className={styles.link} aria-current={active === to ? 'page' : undefined}>
              <Icon size={24} />
              <span>{label}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
