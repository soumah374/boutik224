import { Check, ChevronDown, ChevronUp } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { useMediaQuery } from '../../components/ui/useMediaQuery';
import type { Trade } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { TradeIcon } from './tradeIcons';

/** Trois rangées à 360 px. */
const FIRST = 9;

interface Props {
  trades: Trade[];
  selected: string;
  /** Sans recherche à lancer (production), les métiers se regardent mais ne se touchent pas. */
  onSelect?: (code: string) => void;
}

export function TradeGrid({ trades, selected, onSelect }: Props) {
  const { t } = useTranslation();
  const hidden = trades.findIndex((trade) => trade.code === selected) >= FIRST;
  const [expanded, setExpanded] = useState(hidden);
  // Grand écran et rien d'autre à montrer : toute la liste, sans bouton à toucher.
  const wide = useMediaQuery('(min-width: 1024px)');
  const all = wide && !onSelect;
  const shown = expanded || all ? trades : trades.slice(0, FIRST);

  return (
    <>
      {/* Sans rien à toucher, une liste et non des cartes : rien ne doit ressembler à un bouton. */}
      <ul
        className={onSelect ? styles.trades : styles.tradeList}
        aria-label={t('home.trades')}
        data-clickable={Boolean(onSelect)}
      >
        {shown.map(({ code, name }) => {
          const content = (
            <>
              <span className={styles.disc}>
                <TradeIcon code={code} />
              </span>
              <span className={styles.tradeName}>{name}</span>
            </>
          );
          return (
            <li key={code}>
              {onSelect ? (
                <button
                  type="button"
                  className={styles.trade}
                  aria-pressed={code === selected}
                  onClick={() => onSelect(code === selected ? '' : code)}
                >
                  {content}
                  {code === selected && <Check className={styles.check} size={20} />}
                </button>
              ) : (
                <span className={styles.tradeItem}>{content}</span>
              )}
            </li>
          );
        })}
      </ul>
      {trades.length > FIRST && !all && (
        <Button
          variant="quiet"
          icon={expanded ? ChevronUp : ChevronDown}
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? t('home.lessTrades') : t('home.moreTrades', { count: trades.length })}
        </Button>
      )}
    </>
  );
}
