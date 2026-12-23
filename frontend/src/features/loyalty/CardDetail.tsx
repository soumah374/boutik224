import { ArrowLeft, SearchX } from 'lucide-react';
import { useEffect, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { EmptyState } from '../../components/ui/EmptyState';
import { LoyaltyCard } from '../../components/ui/LoyaltyCard';
import { TradeIcon } from '../home/tradeIcons';
import { isComplete, type CardView } from './cards';
import { place } from './CardList';
import styles from './Cards.module.css';

const day = (date: string) =>
  new Intl.DateTimeFormat('fr-GN', {
    day: 'numeric',
    month: 'long',
    timeZone: 'Africa/Conakry',
  }).format(new Date(date));

export function CardDetail({ card, notice }: { card: CardView | undefined; notice: ReactNode }) {
  const { t } = useTranslation();
  // On arrive souvent du bas de la liste : la carte se montre depuis le haut.
  useEffect(() => {
    document.documentElement.scrollTop = 0;
  }, []);
  const back = (
    <Link className={styles.back} to="/cartes">
      <ArrowLeft size={22} />
      {t('loyalty.back')}
    </Link>
  );

  if (!card) {
    return (
      <main className={styles.page}>
        {back}
        <EmptyState
          icon={SearchX}
          headingLevel={1}
          title={t('loyalty.notFound')}
          text={t('loyalty.notFoundText')}
        />
      </main>
    );
  }
  return (
    <main className={styles.page}>
      {back}
      <div className={styles.detail}>
        <LoyaltyCard
          {...card}
          headingLevel={1}
          subtitle={place(card)}
          icon={<TradeIcon code={card.trade} />}
        />
        <div className={styles.info}>
          <p>{t(isComplete(card) ? 'loyalty.useReward' : 'loyalty.howTo')}</p>
          <p className={styles.muted}>
            {t('loyalty.lastVisit')} <strong>{day(card.lastVisit)}</strong>
          </p>
        </div>
        {notice}
      </div>
    </main>
  );
}
