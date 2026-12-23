import { ChevronDown, ChevronUp, CircleCheck, CircleSlash } from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { DAYS, type Day, type HoursApi } from '../shop/hours';
import { conakryDay, openStatus, type OpenStatus } from './openStatus';
import styles from './PublicShop.module.css';

/** L'heure courante, rafraîchie deux fois par minute. */
function useNow() {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 30_000);
    return () => clearInterval(timer);
  }, []);
  return new Date(Date.now());
}

/** La prochaine échéance, dite en une phrase courte. */
function useDetail() {
  const { t } = useTranslation();
  const name = (day: Day) => t(`shop.days.${day}`).toLowerCase();
  return (status: OpenStatus) => {
    if (status.open) {
      const { until: time, untilDay, untilTomorrow } = status;
      if (time === undefined) return t('publicShop.alwaysOpen');
      if (untilTomorrow) return t('publicShop.closesTomorrow', { time });
      if (untilDay) return t('publicShop.closesDay', { day: name(untilDay), time });
      return t('publicShop.closesAt', { time });
    }
    const { inDays, day, time } = status.next;
    if (inDays === 0) return t('publicShop.opensAt', { time });
    if (inDays === 1) return t('publicShop.opensTomorrow', { time });
    // Dans sept jours, « mercredi » un mercredi se comprendrait comme aujourd'hui.
    const key = inDays === 7 ? 'publicShop.opensNextWeek' : 'publicShop.opensDay';
    return t(key, { day: name(day), time });
  };
}

/** « Ouvert maintenant » ou « Fermé maintenant », avec la prochaine échéance. */
export function ShopStatus({ hours }: { hours: HoursApi }) {
  const { t } = useTranslation();
  const detail = useDetail();
  const status = openStatus(hours, useNow());
  if (!status) return null;
  const Icon = status.open ? CircleCheck : CircleSlash;

  return (
    <p className={styles.status} data-open={status.open}>
      <Icon size={24} />
      <strong>{t(status.open ? 'publicShop.open' : 'publicShop.closed')}</strong>
      <span>{detail(status)}</span>
    </p>
  );
}

/**
 * Les horaires du jour, puis la semaine à la demande (jour courant mis en avant). Rien sans
 * horaires renseignés.
 */
export function ShopWeek({ hours }: { hours: HoursApi }) {
  const { t } = useTranslation();
  const [all, setAll] = useState(false);
  const id = useId();
  const today = conakryDay(useNow());
  if (Object.keys(hours).length === 0) return null;
  const ranges = (day: Day) =>
    hours[day]?.map(([start, end]) => `${start} – ${end}`).join(', ') ?? t('shop.closedDay');

  return (
    <section className={styles.hours} aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>{t('publicShop.hours')}</h2>
      {!all && (
        <p className={styles.today}>
          {t('publicShop.todayHours')} <strong>{ranges(today)}</strong>
        </p>
      )}
      {all && (
        <table className={styles.week} id={id}>
          <caption className="sr-only">{t('publicShop.hours')}</caption>
          <tbody>
            {DAYS.map((day) => (
              <tr key={day} data-today={day === today}>
                <th scope="row">
                  {t(`shop.days.${day}`)}
                  {day === today && <span> ({t('publicShop.today')})</span>}
                </th>
                <td>{ranges(day)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Button
        variant="quiet"
        icon={all ? ChevronUp : ChevronDown}
        className={styles.allHours}
        aria-expanded={all}
        aria-controls={all ? id : undefined}
        onClick={() => setAll(!all)}
      >
        {t(all ? 'publicShop.hideHours' : 'publicShop.allHours')}
      </Button>
    </section>
  );
}
