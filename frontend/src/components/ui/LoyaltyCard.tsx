import { Check, Gift } from 'lucide-react';
import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { FieldMessage } from './FieldMessage';
import styles from './LoyaltyCard.module.css';
import { Motif } from './Motif';
import { RetryButton } from './RetryButton';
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
  | { error: string; cause?: unknown; onRetry: () => void; loading?: false }
  | ({ loading?: false; error?: undefined } & LoyaltyCardContent)
) & {
  headingLevel?: 1 | 2 | 3 | 4;
  /** Métier et quartier, sous le nom. */
  subtitle?: string;
  /** Pictogramme du métier, décoratif. */
  icon?: ReactNode;
  /** Action sous la récompense. */
  children?: ReactNode;
};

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
          <FieldMessage id={`${titleId}-error`} error={props.error} announce={false} />
        </div>
        <RetryButton error={props.cause} onRetry={props.onRetry} />
      </div>
    );
  }
  const { shopName, total, reward, justStamped, subtitle, icon, children } = props;
  const stamps = Math.min(Math.max(props.stamps, 0), total);
  const Heading = `h${props.headingLevel ?? 3}` as const;
  return (
    <article className={styles.card} aria-labelledby={titleId}>
      <div className={styles.motif}>
        <Motif variant="fill" />
      </div>
      {/* Aplat : le motif ne passe jamais derrière le texte. */}
      <div className={styles.panel}>
        <div className={styles.head}>
          {icon && (
            <span className={styles.icon} aria-hidden="true">
              {icon}
            </span>
          )}
          <div className={styles.names}>
            <Heading id={titleId} className={styles.title}>
              {shopName}
            </Heading>
            {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
        </div>
        <p className={styles.progress}>{t('ui.loyalty.progress', { stamps, total })}</p>
        {/* 12 tampons se rangent par six, les autres programmes par cinq. */}
        <div className={styles.slots} data-columns={total % 6 === 0 ? 6 : 5} aria-hidden="true">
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
                {i === total - 1 ? <Gift size={20} /> : i + 1}
              </span>
            ),
          )}
        </div>
        <p className={styles.reward} data-ready={stamps === total}>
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
        {children}
      </div>
    </article>
  );
}
