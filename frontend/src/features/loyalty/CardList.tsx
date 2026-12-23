import { ChevronDown, CreditCard, Gift, House } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigationType } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { EmptyState } from '../../components/ui/EmptyState';
import { LoyaltyCard } from '../../components/ui/LoyaltyCard';
import { TradeIcon } from '../home/tradeIcons';
import { isComplete, sortCards, type CardView } from './cards';
import styles from './Cards.module.css';
import { useListMemory, type ListMemory } from './listMemory';

const PAGE = 10;

export function HomeLink() {
  const { t } = useTranslation();
  return (
    <Link className={cx(button.button, button.secondary, styles.action)} to="/">
      <House size={22} />
      <span>{t('soon.home')}</span>
    </Link>
  );
}

/**
 * Au retour d'un détail (bouton « Toutes mes cartes » ou retour du téléphone), le focus et la
 * hauteur reviennent à la carte d'origine. Une arrivée par la navigation ne déplace rien.
 */
function useReturnToCard(memory: ListMemory) {
  const type = useNavigationType();
  const state = useLocation().state as { back?: boolean } | null;
  const root = useRef<HTMLDivElement>(null);
  const returning = useRef(type === 'POP' || state?.back === true);
  useEffect(() => {
    if (!returning.current) return;
    const links = root.current?.querySelectorAll<HTMLElement>('[data-card]') ?? [];
    const link = [...links].find((item) => item.dataset.card === memory.cardId);
    if (!link) return;
    if (memory.scroll !== undefined) document.documentElement.scrollTop = memory.scroll;
    link.focus({ preventScroll: memory.scroll !== undefined });
  }, [memory]);
  return root;
}

/**
 * Toutes les cartes en entier, la plus avancée d'abord : elle seule porte le motif. Le nom d'une
 * carte ouvre son détail. `action` se place sous la première.
 */
export function CardList({
  cards,
  action,
}: {
  cards: CardView[];
  action?: (card: CardView) => ReactNode;
}) {
  const { t } = useTranslation();
  const memory = useListMemory();
  const [pages, setPages] = useState(memory.pages);
  const root = useReturnToCard(memory);
  /** Rang de la première carte ajoutée quand « Charger plus » disparaît sous le doigt. */
  const toFocus = useRef<number>();
  useEffect(() => {
    if (toFocus.current === undefined) return;
    root.current?.querySelectorAll<HTMLElement>('[data-card]')[toFocus.current]?.focus();
    toFocus.current = undefined;
  }, [pages, root]);
  const open = () => {
    memory.scroll = document.documentElement.scrollTop;
  };
  const sorted = sortCards(cards);

  if (sorted.length === 0) {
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
  const shown = sorted.slice(0, pages * PAGE);
  const loadMore = () => {
    if (sorted.length <= (pages + 1) * PAGE) toFocus.current = shown.length;
    memory.pages = pages + 1;
    setPages(pages + 1);
  };

  return (
    <div ref={root}>
      {/* Une seule récompense : sa carte le dit déjà. */}
      {ready > 1 && (
        <p className={styles.summary}>
          <Gift size={22} />
          <span>{t('loyalty.ready', { count: ready })}</span>
        </p>
      )}
      <ul className={styles.cards} aria-label={t('loyalty.list')}>
        {shown.map((card, index) => (
          <li key={card.id}>
            <LoyaltyCard
              {...card}
              headingLevel={2}
              eyebrow={t('loyalty.list')}
              {...(card.quartier && { subtitle: card.quartier })}
              tag={<CardTag card={card} />}
              framed={index === 0}
              link={{ to: `/cartes/${card.id}`, id: card.id, onOpen: open }}
            >
              {index === 0 && action?.(card)}
            </LoyaltyCard>
          </li>
        ))}
      </ul>
      {sorted.length > shown.length && (
        <Button variant="secondary" icon={ChevronDown} className={styles.action} onClick={loadMore}>
          {t('ui.loadMore')}
        </Button>
      )}
    </div>
  );
}

export function CardTag({ card }: { card: CardView }) {
  if (!card.tradeName) return null;
  return (
    <span className={styles.tag} data-trade-tag>
      <TradeIcon code={card.trade} size={18} />
      {card.tradeName}
    </span>
  );
}
