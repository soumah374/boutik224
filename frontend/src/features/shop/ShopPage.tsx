import { Eye, MessageCircle, Pencil, Store } from 'lucide-react';
import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor } from '../../api/errors';
import button from '../../components/ui/Button.module.css';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import styles from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { formatPhone } from '../../lib/phone';
import { DAYS, hoursFromApi } from './hours';
import { useTrades } from './referentialsApi';
import { NoShop } from './NoShop';
import shop from './Shop.module.css';
import { useMyShop, type Shop } from './shopApi';

/** Seuls les liens WhatsApp de wa.me sont affichés : on ne suit jamais une autre URL. */
const WHATSAPP_URL = /^https:\/\/wa\.me\/\d+$/;

function Skeleton({ label }: { label: string }) {
  return (
    <div role="status" aria-label={label} aria-busy="true">
      <div className="skeleton" />
      <div className="skeleton" />
    </div>
  );
}

function ShopHours({ opening }: { opening: unknown }) {
  const { t } = useTranslation();
  const hours = hoursFromApi(opening);
  return (
    <dl className={shop.week}>
      {DAYS.map((day) => (
        <div key={day}>
          <dt>{t(`shop.days.${day}`)}</dt>
          <dd>
            {hours[day].length === 0
              ? t('shop.closedDay')
              : hours[day].map((r) => `${r.start} – ${r.end}`).join(', ')}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function TradeNames({ codes }: { codes: string[] }) {
  const trades = useTrades();
  const names = new Map((trades.data ?? []).map((trade) => [trade.code, trade.name]));
  return <>{codes.map((code) => names.get(code) ?? code).join(', ')}</>;
}

function ShopDetails({ shop: mine }: { shop: Shop }) {
  const { t } = useTranslation();
  const place = [mine.quartier?.name, mine.commune?.name].filter(Boolean).join(', ');
  const whatsapp = mine.whatsapp_url && WHATSAPP_URL.test(mine.whatsapp_url) && mine.whatsapp_url;
  return (
    <>
      <div className={styles.header}>
        <span className={styles.avatar}>
          <Store size={36} />
        </span>
        <div className={styles.identity}>
          <h1>{mine.name}</h1>
          <p className={shop.status}>{t(`shop.status.${mine.status ?? 'registered'}`)}</p>
        </div>
      </div>
      <div className={cx(styles.actions, styles.state)}>
        {mine.status !== 'closed' && (
          <ButtonLink icon={Pencil} to="/vitrine/modifier">
            {t('shop.edit')}
          </ButtonLink>
        )}
        {mine.status === 'active' && (
          <ButtonLink variant="secondary" icon={Eye} to={`/shops/${mine.id}`}>
            {t('shop.publicLink')}
          </ButtonLink>
        )}
      </div>
      <div className={styles.layout}>
        <section className={styles.card} aria-labelledby="shop-info">
          <h2 id="shop-info">{t('shop.info')}</h2>
          <dl className={shop.info}>
            <dt>{t('shop.fields.trades')}</dt>
            <dd>{mine.trades.length ? <TradeNames codes={mine.trades} /> : t('shop.notSet')}</dd>
            <dt>{t('shop.fields.place')}</dt>
            <dd>{place || t('shop.notSet')}</dd>
            <dt>{t('shop.fields.phone')}</dt>
            <dd>{mine.phone ? formatPhone(mine.phone) : t('shop.notSet')}</dd>
          </dl>
          {whatsapp && (
            <a
              className={cx(button.button, button.secondary)}
              href={whatsapp}
              target="_blank"
              rel="noopener noreferrer"
            >
              <MessageCircle size={22} />
              <span>{t('shop.whatsappLink')}</span>
            </a>
          )}
          <p className={styles.muted}>{t('shop.laterNote')}</p>
        </section>
        <section className={styles.card} aria-labelledby="shop-hours">
          <h2 id="shop-hours">{t('shop.fields.hours')}</h2>
          <ShopHours opening={mine.opening_hours} />
        </section>
      </div>
    </>
  );
}

export default function ShopPage() {
  const { t } = useTranslation();
  const mine = useMyShop();
  const online = useOnline();
  const notice = (useLocation().state as { notice?: string } | null)?.notice;

  // Hors ligne, la requête attend : un squelette ne finirait jamais.
  if (mine.data === undefined && !online) {
    return (
      <main className={styles.page}>
        <p role="status">{t('common.needsNetwork')}</p>
      </main>
    );
  }
  if (mine.isPending) {
    return (
      <main className={styles.page}>
        <Skeleton label={t('shop.loading')} />
      </main>
    );
  }
  if (mine.isError) {
    const forbidden = mine.error instanceof ApiError && mine.error.status === 403;
    return (
      <main className={styles.page}>
        <p role="alert">{forbidden ? t('shop.notProfessional') : messageFor(mine.error)}</p>
        {!forbidden && <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />}
      </main>
    );
  }
  if (mine.data === null) {
    return (
      <main className={cx(styles.page, styles.narrow)}>
        <NoShop titled />
      </main>
    );
  }
  return (
    <main className={styles.page}>
      {notice && (
        <p role="status" className={shop.notice}>
          {t(`shop.notice.${notice}`)}
        </p>
      )}
      <ShopDetails shop={mine.data} />
    </main>
  );
}
