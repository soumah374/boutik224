import { CreditCard, Search, Store, Tag, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { EmptyState } from '../ui/EmptyState';

const ICONS = { search: Search, cards: CreditCard, shop: Store, listing: Tag } satisfies Record<
  string,
  LucideIcon
>;

/** Destination pas encore construite : on le dit, avec un seul chemin, vers l'accueil. */
export function ComingSoon({ page }: { page: keyof typeof ICONS }) {
  const { t } = useTranslation();
  return (
    <main>
      <EmptyState
        icon={ICONS[page]}
        headingLevel={1}
        title={t(`soon.${page}`)}
        text={t('soon.label')}
      />
      <Link className="button" to="/">
        {t('soon.home')}
      </Link>
    </main>
  );
}
