import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError, messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import styles from './Admin.module.css';
import { AdminRefused } from './AdminRefused';
import './adminTexts';
import {
  DEFAULT_PERIOD,
  PERIODS,
  useDashboard,
  type Dashboard,
  type Figures,
} from './dashboardApi';
import { DashboardFigures } from './DashboardFigures';
import { formatDay } from './figures';

const nothing = (figures: Figures) =>
  [
    figures.signups.total,
    figures.active_pros,
    figures.reviews,
    figures.revenue.collected,
    figures.revenue.refunded,
    figures.sms.sent,
  ].every((value) => value === 0);

const isEmpty = ({ period, previous, active_shops, refunds_due }: Dashboard) =>
  nothing(period) && nothing(previous) && active_shops === 0 && refunds_due === 0;

/** Même découpage que les chiffres, pour que la page ne saute pas à leur arrivée. */
function Loading({ label }: { label: string }) {
  return (
    <div role="status" aria-label={label} aria-busy="true" className={styles.sections}>
      {[3, 2, 4].map((cards, section) => (
        <div key={section} aria-hidden="true">
          <div className={styles.placeholderTitle} />
          <div className={styles.metrics}>
            {Array.from({ length: cards }, (_, i) => (
              <div key={i} className={styles.placeholder} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export default function AdminDashboardPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const days = PERIODS.find((d) => String(d) === params.get('days')) ?? DEFAULT_PERIOD;
  const dashboard = useDashboard(days);
  const online = useOnline();
  const data = dashboard.data;
  const refused = dashboard.error instanceof ApiError && dashboard.error.status === 403;
  useDocumentTitle(t(refused ? 'admin.deniedTitle' : 'admin.dashboard.title'));

  // Avant les chiffres déjà lus : un accès retiré ne les laisse pas à l'écran.
  if (refused) {
    return <AdminRefused reason="denied" />;
  }

  return (
    <>
      <h1>{t('admin.dashboard.title')}</h1>
      <nav aria-label={t('admin.dashboard.periods')}>
        <ul className={styles.periods}>
          {PERIODS.map((d) => (
            <li key={d}>
              <Link to={`?days=${d}`} replace aria-current={d === days ? 'true' : undefined}>
                {t('admin.dashboard.days', { count: d })}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {dashboard.isError && (
        <div className={styles.state}>
          <p role="alert">{messageFor(dashboard.error)}</p>
          <RetryButton error={dashboard.error} onRetry={() => void dashboard.refetch()} />
        </div>
      )}
      {data && (
        <>
          <p className={styles.range}>
            {t('admin.dashboard.range', {
              from: formatDay(data.period.from),
              to: formatDay(data.period.to),
            })}
          </p>
          <p className={styles.note}>
            {t('admin.dashboard.compared', {
              from: formatDay(data.previous.from),
              to: formatDay(data.previous.to),
            })}{' '}
            {t('admin.dashboard.today')}
          </p>
          {isEmpty(data) && <p className={styles.empty}>{t('admin.dashboard.empty')}</p>}
          <DashboardFigures dashboard={data} />
        </>
      )}
      {/* Hors ligne, la requête attend : un squelette ne finirait jamais. */}
      {!data && !online && <p role="status">{t('common.needsNetwork')}</p>}
      {!data && online && dashboard.isPending && <Loading label={t('admin.dashboard.loading')} />}
    </>
  );
}
