import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { formatGnf } from '../../lib/money';
import styles from './Admin.module.css';
import type { Dashboard } from './dashboardApi';
import { changeBetween, formatCount, formatRate } from './figures';
import { Help, Metric, Trend } from './Metric';

const ROLES = ['client', 'pro', 'ambassador'] as const;

/** Seul « GNF » peut passer à la ligne, jamais les chiffres. */
const gnf = (amount: number) => formatGnf(amount).replace(/\u00a0GNF$/, ' GNF');

export function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <ul className={styles.metrics}>{children}</ul>
    </section>
  );
}

/** Indicateur chiffré ordinaire, avec son évolution. */
function Amount({
  label,
  current,
  previous,
  format = formatCount,
  level,
  children,
}: {
  label: string;
  current: number;
  previous: number;
  format?: (value: number) => string;
  level?: 'h3' | 'h4';
  children?: ReactNode;
}) {
  return (
    <Metric
      label={label}
      value={format(current)}
      previous={format(previous)}
      {...(level && { level })}
    >
      <Trend change={changeBetween(current, previous)} />
      {children}
    </Metric>
  );
}

function Activity({ period, previous, active_shops }: Dashboard) {
  const { t } = useTranslation();
  const retention = (value: number | null, unknown: string) =>
    value === null ? t(unknown) : formatRate(value);
  return (
    <Section title={t('admin.dashboard.sections.activity')}>
      <Amount
        label={t('admin.dashboard.signups')}
        current={period.signups.total}
        previous={previous.signups.total}
      >
        <ul className={styles.roles}>
          {ROLES.map((role) => (
            <Amount
              key={role}
              level="h4"
              label={t(`admin.dashboard.roles.${role}`)}
              current={period.signups[role]}
              previous={previous.signups[role]}
            />
          ))}
        </ul>
        <Help topic="signups" />
      </Amount>
      <Amount
        label={t('admin.dashboard.activePros')}
        current={period.active_pros}
        previous={previous.active_pros}
      >
        <p>{t('admin.dashboard.activeShops', { value: formatCount(active_shops) })}</p>
        <Help topic="activePros" />
      </Amount>
      {/* Pas d'évolution : les deux taux ne sont pas calculés à règles égales. */}
      <Metric
        label={t('admin.dashboard.retention')}
        value={retention(period.retention, 'admin.dashboard.noBase')}
        previous={retention(previous.retention, 'admin.dashboard.noBaseShort')}
      >
        <p className={styles.note}>{t('admin.dashboard.retentionNote')}</p>
        <Help topic="retention" />
      </Metric>
    </Section>
  );
}

function Reviews({ period, previous }: Dashboard) {
  const { t } = useTranslation();
  const average = (value: number | null, unknown: string) =>
    value === null ? t(unknown) : t('admin.dashboard.outOfFive', { value: formatCount(value) });
  const change = changeBetween(period.review_average, previous.review_average);
  const gap = Math.abs((period.review_average ?? 0) - (previous.review_average ?? 0));
  return (
    <Section title={t('admin.dashboard.sections.reviews')}>
      <Amount
        label={t('admin.dashboard.reviews')}
        current={period.reviews}
        previous={previous.reviews}
      />
      <Metric
        label={t('admin.dashboard.average')}
        value={average(period.review_average, 'admin.dashboard.noReview')}
        previous={average(previous.review_average, 'admin.dashboard.noReviewShort')}
      >
        {/* Une note se compare en points, pas en pourcentage. */}
        <Trend
          change={change}
          difference={t('admin.dashboard.point', { count: gap, value: formatCount(gap) })}
        />
      </Metric>
    </Section>
  );
}

function Revenue({ period, previous, refunds_due }: Dashboard) {
  const { t } = useTranslation();
  return (
    <Section title={t('admin.dashboard.sections.revenue')}>
      <Amount
        label={t('admin.dashboard.collected')}
        current={period.revenue.collected}
        previous={previous.revenue.collected}
        format={gnf}
      >
        <Help topic="collected" />
      </Amount>
      <Amount
        label={t('admin.dashboard.refunded')}
        current={period.revenue.refunded}
        previous={previous.revenue.refunded}
        format={gnf}
      />
      <Amount
        label={t('admin.dashboard.net')}
        current={period.revenue.net}
        previous={previous.revenue.net}
        format={gnf}
      >
        {period.revenue.net < 0 && (
          <p className={styles.note}>{t('admin.dashboard.negativeNet')}</p>
        )}
      </Amount>
      <Metric label={t('admin.dashboard.refundsDue')} value={gnf(refunds_due)}>
        <p className={styles.note}>{t('admin.dashboard.refundsDueNote')}</p>
      </Metric>
    </Section>
  );
}

function Sms({ period, previous }: Dashboard) {
  const { t } = useTranslation();
  const unpriced = (sms: Dashboard['period']['sms']) =>
    t('admin.dashboard.unpriced', { providers: sms.providers_without_price.join(', ') });
  const before =
    previous.sms.cost === null
      ? `${t('admin.dashboard.unknownCostShort')} (${unpriced(previous.sms).replace(/^P/, 'p')})`
      : gnf(previous.sms.cost);
  return (
    <Section title={t('admin.dashboard.sections.sms')}>
      <Amount
        label={t('admin.dashboard.smsSent')}
        current={period.sms.sent}
        previous={previous.sms.sent}
      />
      <Metric
        label={t('admin.dashboard.smsCost')}
        value={period.sms.cost === null ? t('admin.dashboard.unknownCost') : gnf(period.sms.cost)}
        previous={before}
      >
        {period.sms.cost === null && <p>{unpriced(period.sms)}</p>}
        <Trend change={changeBetween(period.sms.cost, previous.sms.cost)} />
        <Help topic="smsCost" />
      </Metric>
    </Section>
  );
}

export function DashboardFigures({ dashboard }: { dashboard: Dashboard }) {
  return (
    <div className={styles.sections}>
      <Activity {...dashboard} />
      <Reviews {...dashboard} />
      <Revenue {...dashboard} />
      <Sms {...dashboard} />
    </div>
  );
}
