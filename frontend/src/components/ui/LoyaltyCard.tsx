import { Check, ChevronRight, Gift } from 'lucide-react';
import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { FieldMessage } from './FieldMessage';
import styles from './LoyaltyCard.module.css';
import { Motif } from './Motif';
import { QrCode } from './QrCode';
import { RetryButton } from './RetryButton';
import { Skeleton } from './Skeleton';

export interface LoyaltyCardContent {
  shopName: string;
  stamps: number;
  total: number;
  reward: string;
  /** Le dernier tampon vient d'être posé : seul moment festif de l'interface. */
  justStamped?: boolean;
  /** Date ISO de fin de validité. */
  validUntil?: string;
  /** Contenu du QR code que le professionnel lit. */
  qrValue?: string;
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
  /** Surtitre de la carte. */
  eyebrow?: string;
  /** Étiquette du métier, en haut à droite. */
  tag?: ReactNode;
  /** Encadrée du motif : une seule carte par écran. */
  framed?: boolean;
  /** Le nom ouvre le détail de la carte. */
  link?: { to: string; id: string; onOpen: () => void };
  /** Action sous la carte. */
  children?: ReactNode;
};

const longDay = new Intl.DateTimeFormat('fr-GN', { dateStyle: 'long', timeZone: 'Africa/Conakry' });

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
  const { eyebrow, tag, framed = true, link, validUntil, qrValue } = props;
  const stamps = Math.min(Math.max(props.stamps, 0), total);
  const Heading = `h${props.headingLevel ?? 3}` as const;
  return (
    <article className={styles.card} data-framed={framed} aria-labelledby={titleId}>
      {framed && (
        <div className={styles.motif}>
          <Motif variant="border" />
        </div>
      )}
      {/* Aplat : le motif ne passe jamais derrière le texte. */}
      <div className={styles.panel}>
        <div className={styles.head}>
          {icon && (
            <span className={styles.icon} aria-hidden="true">
              {icon}
            </span>
          )}
          <div className={styles.names}>
            {eyebrow && <p className={styles.eyebrow}>{eyebrow}</p>}
            <Heading id={titleId} className={styles.title}>
              {link ? (
                <Link
                  className={styles.link}
                  to={link.to}
                  data-card={link.id}
                  onClick={link.onOpen}
                >
                  {shopName}
                  <ChevronRight size={22} />
                </Link>
              ) : (
                shopName
              )}
            </Heading>
            {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
          {tag}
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
                <Check size={24} strokeWidth={2.5} />
              </span>
            ) : (
              <span key={i} data-stamp="empty" className={styles.empty}>
                {i + 1}
              </span>
            ),
          )}
        </div>
        {stamps === total ? (
          <p className={styles.ready}>
            <Gift size={20} />
            <strong>{t('ui.loyalty.ready')}</strong>
          </p>
        ) : (
          <p className={styles.left}>{t('ui.loyalty.left', { count: total - stamps })}</p>
        )}
        <div className={styles.reward} data-ready={stamps === total}>
          <p>{t('ui.loyalty.reward')}</p>
          <p>{reward}</p>
        </div>
        {(validUntil || qrValue) && (
          <div className={styles.bottom}>
            {validUntil && (
              <p className={styles.validity}>
                {t('ui.loyalty.validUntil', { date: longDay.format(new Date(validUntil)) })}
              </p>
            )}
            {qrValue && (
              <div className={styles.qr}>
                <QrCode value={qrValue} label={t('ui.loyalty.qrTitle')} />
                <p>{t('ui.loyalty.qrTitle')}</p>
                <p>{t('ui.loyalty.qrHelp')}</p>
              </div>
            )}
          </div>
        )}
        {children && <div className={styles.action}>{children}</div>}
      </div>
    </article>
  );
}
