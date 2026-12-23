import { Link, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { DAYS, hoursFromApi } from './hours';
import { useTrades } from './referentialsApi';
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
    <dl>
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

function ShopDetails({ shop }: { shop: Shop }) {
  const { t } = useTranslation();
  const place = [shop.quartier?.name, shop.commune?.name].filter(Boolean).join(', ');
  const whatsapp = shop.whatsapp_url && WHATSAPP_URL.test(shop.whatsapp_url) && shop.whatsapp_url;
  return (
    <section aria-labelledby="shop-title">
      <h1 id="shop-title">{shop.name}</h1>
      <p>
        <strong>{t(`shop.status.${shop.status ?? 'registered'}`)}</strong>
      </p>
      <dl>
        <dt>{t('shop.fields.place')}</dt>
        <dd>{place || t('shop.notSet')}</dd>
        <dt>{t('shop.fields.trades')}</dt>
        <dd>{shop.trades.length ? <TradeNames codes={shop.trades} /> : t('shop.notSet')}</dd>
        <dt>{t('shop.fields.phone')}</dt>
        <dd>{shop.phone || t('shop.notSet')}</dd>
      </dl>
      {whatsapp && (
        <a className="button" href={whatsapp} target="_blank" rel="noopener noreferrer">
          {t('shop.whatsappLink')}
        </a>
      )}
      <h2>{t('shop.fields.hours')}</h2>
      <ShopHours opening={shop.opening_hours} />
      <p>{t('shop.laterNote')}</p>
      {shop.status === 'active' && (
        <p>
          <Link to={`/shops/${shop.id}`}>{t('shop.publicLink')}</Link>
        </p>
      )}
      {shop.status !== 'closed' && (
        <Link className="button" to="/vitrine/modifier">
          {t('shop.edit')}
        </Link>
      )}
    </section>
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
      <main>
        <p role="status">{t('common.needsNetwork')}</p>
      </main>
    );
  }
  if (mine.isPending) {
    return (
      <main>
        <Skeleton label={t('shop.loading')} />
      </main>
    );
  }
  if (mine.isError) {
    const forbidden = mine.error instanceof ApiError && mine.error.status === 403;
    return (
      <main>
        <p role="alert">{forbidden ? t('shop.notProfessional') : messageFor(mine.error)}</p>
        {!forbidden && <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />}
      </main>
    );
  }
  if (mine.data === null) {
    return (
      <main>
        <h1>{t('shop.none.title')}</h1>
        <p>{t('shop.none.text')}</p>
        <Link className="button" to="/vitrine/nouvelle">
          {t('shop.none.create')}
        </Link>
      </main>
    );
  }
  return (
    <main>
      {notice && <p role="status">{t(`shop.notice.${notice}`)}</p>}
      <ShopDetails shop={mine.data} />
    </main>
  );
}
