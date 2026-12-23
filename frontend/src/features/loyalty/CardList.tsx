import { ChevronDown, ChevronRight, CreditCard, Eye, Gift, House } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { EmptyState } from '../../components/ui/EmptyState';
import { LoyaltyCard } from '../../components/ui/LoyaltyCard';
import { TradeIcon } from '../home/tradeIcons';
import { isComplete, sortCards, type CardView } from './cards';
import styles from './Cards.module.css';

const PAGE = 10;

export const place = ({ tradeName, quartier }: CardView) =>
  [tradeName, quartier].filter(Boolean).join(' · ');

export function HomeLink() {
  const { t } = useTranslation();
  return (
    <Link className={cx(button.button, button.secondary, styles.action)} to="/">
      <House size={22} />
      <span>{t('soon.home')}</span>
    </Link>
  );
}

/** Une ligne de la liste : toute la ligne ouvre la carte. Aucun motif ici. */
function Row({ card }: { card: CardView }) {
  const { t } = useTranslation();
  const stamps = Math.min(card.stamps, card.total);
  return (
    <Link className={styles.row} to={`/cartes/${card.id}`}>
      <span className={styles.disc} aria-hidden="true">
        <TradeIcon code={card.trade} />
      </span>
      <span className={styles.rowText}>
        <span className={styles.shop}>{card.shopName}</span>
        {place(card) && <span className={styles.muted}>{place(card)}</span>}
        <span className={styles.count}>
          {t('ui.loyalty.progress', { stamps, total: card.total })}
        </span>
        <span className={styles.dots} aria-hidden="true">
          {Array.from({ length: card.total }, (_, i) => (
            <span key={i} data-filled={i < stamps} />
          ))}
        </span>
        {isComplete(card) ? (
          <span className={styles.ready}>
            <Gift size={20} />
            {t('ui.loyalty.ready')}
          </span>
        ) : (
          <span>{t('ui.loyalty.left', { count: card.total - stamps })}</span>
        )}
      </span>
      <ChevronRight className={styles.chevron} size={24} />
    </Link>
  );
}

/**
 * La carte la plus avancée est montrée en entier, avec le motif : c'est le seul emplacement de
 * motif de l'écran. Les autres tiennent en lignes sobres.
 */
export function CardList({ cards }: { cards: CardView[] }) {
  const { t } = useTranslation();
  const [pages, setPages] = useState(1);
  const [featured, ...others] = sortCards(cards);

  if (!featured) {
    return (
      <>
        <EmptyState
          icon={CreditCard}
          title={t('loyalty.emptyTitle')}
          text={t('loyalty.emptyText')}
        />
        <HomeLink />
      </>
    );
  }
  const ready = cards.filter(isComplete).length;
  const shown = others.slice(0, pages * PAGE);

  return (
    <>
      {/* Une seule récompense : la carte en grand le dit déjà. */}
      {ready > 1 && (
        <p className={styles.summary}>
          <Gift size={22} />
          <span>{t('loyalty.ready', { count: ready })}</span>
        </p>
      )}
      <div className={styles.columns}>
        <div className={styles.featured}>
          <LoyaltyCard
            {...featured}
            headingLevel={2}
            subtitle={place(featured)}
            icon={<TradeIcon code={featured.trade} />}
          >
            <Link
              className={cx(button.button, button.primary, styles.action)}
              to={`/cartes/${featured.id}`}
            >
              <Eye size={22} />
              <span>
                {t('loyalty.open')} <span className="sr-only">{featured.shopName}</span>
              </span>
            </Link>
          </LoyaltyCard>
        </div>
        {others.length > 0 && (
          <section>
            <h2 id="other-cards" className={styles.subheading}>
              {t('loyalty.others')}
            </h2>
            <ul className={styles.list} aria-labelledby="other-cards">
              {shown.map((card) => (
                <li key={card.id}>
                  <Row card={card} />
                </li>
              ))}
            </ul>
            {others.length > shown.length && (
              <Button
                variant="secondary"
                icon={ChevronDown}
                className={styles.action}
                onClick={() => setPages(pages + 1)}
              >
                {t('ui.loadMore')}
              </Button>
            )}
          </section>
        )}
      </div>
    </>
  );
}
