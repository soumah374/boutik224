import { Check, ChevronDown, ChevronUp } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import type { Trade } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { TradeIcon } from './tradeIcons';

/** Les six métiers de la maquette, dans son ordre, avec leur nom court. */
const FEATURED = [
  'couture',
  'coiffure',
  'mecanique-auto',
  'mecanique',
  'electricite-batiment',
  'restauration-traiteur',
  'reparation-telephone',
];
const FIRST = 6;

interface Props {
  trades: Trade[];
  selected: string;
  /** Sans recherche à lancer (production), les métiers se regardent mais ne se touchent pas. */
  onSelect?: (code: string) => void;
}

/** Les métiers vedettes d'abord ; un référentiel qui ne les a pas montre ses premiers. */
function split(trades: Trade[]) {
  const featured = FEATURED.flatMap((code) => trades.filter((t) => t.code === code));
  const ordered = [...featured, ...trades.filter((t) => !featured.includes(t))];
  const count = featured.length || FIRST;
  return { ordered, count: Math.min(count, FIRST) };
}

export function TradeGrid({ trades, selected, onSelect }: Props) {
  const { t, i18n } = useTranslation();
  const { ordered, count } = split(trades);
  const hidden = ordered.findIndex((trade) => trade.code === selected) >= count;
  const [expanded, setExpanded] = useState(hidden);
  const shown = expanded ? ordered : ordered.slice(0, count);
  const short = (code: string, name: string) =>
    FEATURED.includes(code) && i18n.exists(`home.short.${code}`) ? t(`home.short.${code}`) : name;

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
              <TradeIcon code={code} size={30} />
              <span className={styles.tradeName}>{short(code, name)}</span>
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
      {trades.length > count && (
        <Button
          variant="quiet"
          className={styles.all}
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
