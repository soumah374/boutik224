import { BadgeCheck, BriefcaseBusiness, MapPinCheck, Zap, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import styles from './Badge.module.css';
import { cx } from './cx';

export type BadgeKind = 'phone' | 'pro' | 'field' | 'sponsored';

const ICONS: Record<BadgeKind, LucideIcon> = {
  phone: BadgeCheck,
  pro: BriefcaseBusiness,
  field: MapPinCheck,
  sponsored: Zap,
};

export function Badge({ kind }: { kind: BadgeKind }) {
  const { t } = useTranslation();
  const Icon = ICONS[kind];
  return (
    <span className={cx(styles.badge, styles[kind])}>
      <Icon size={16} />
      {t(`ui.badge.${kind}`)}
    </span>
  );
}
