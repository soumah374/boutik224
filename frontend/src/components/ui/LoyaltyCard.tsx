import { Check, Gift, RefreshCw } from 'lucide-react';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';
import { FieldMessage } from './FieldMessage';
import styles from './LoyaltyCard.module.css';
import { Motif } from './Motif';
import { Skeleton } from './Skeleton';

export interface LoyaltyCardContent {
  shopName: string;
  stamps: number;
  total: number;
  reward: string;
  /** Le dernier tampon vient d'être posé : seul moment festif de l'interface. */
  justStamped?: boolean;
}

type Props = (
  | { loading: true }
  | { error: string; onRetry: () => void; loading?: false }
  | ({ loading?: false; error?: undefined } & LoyaltyCardContent)
) & { headingLevel?: 2 | 3 | 4 };

export function LoyaltyCard(props: Props) {
  const { t } = useTranslation();
  const titleId = useId();
  if (props.loading) {
    return (
      <div className={styles.plain}>
        <Skeleton lines={4} />
      </div>
    );
  }
  if (props.error !== undefined) {
    return (
      <div className={styles.plain}>
        <div role="alert">
          <FieldMessage id={`${titleId}-error`} error={props.error} />
        </div>
        <Button variant="secondary" icon={RefreshCw} onClick={props.onRetry}>
          {t('common.retry')}
        </Button>
      </div>
    );
  }
  const { shopName, total, reward, justStamped } = props;
  const stamps = Math.min(Math.max(props.stamps, 0), total);
  const Heading = `h${props.headingLevel ?? 3}` as const;
  return (
    <article className={styles.card} aria-labelledby={titleId}>
      <div className={styles.motif}>
        <Motif variant="fill" />
      </div>
      {/* Aplat : le motif ne passe jamais derrière le texte. */}
      <div className={styles.panel}>
        <Heading id={titleId} className={styles.title}>
          {shopName}
        </Heading>
        <p className={styles.progress}>{t('ui.loyalty.progress', { stamps, total })}</p>
        <div className={styles.slots} aria-hidden="true">
          {Array.from({ length: total }, (_, i) =>
            i < stamps ? (
              <span
                key={i}
                data-stamp="filled"
                data-new={(justStamped && i === stamps - 1) || undefined}
                className={styles.filled}
              >
                <Check size={24} strokeWidth={3} />
              </span>
            ) : (
              <span key={i} data-stamp="empty" className={styles.empty}>
                {i + 1}
              </span>
            ),
          )}
        </div>
        <p className={styles.reward}>
          <Gift size={24} />
          <span>
            <strong>
              {stamps === total
                ? t('ui.loyalty.ready')
                : t('ui.loyalty.left', { count: total - stamps })}
            </strong>
            <br />
            {reward}
          </span>
        </p>
      </div>
    </article>
  );
}
