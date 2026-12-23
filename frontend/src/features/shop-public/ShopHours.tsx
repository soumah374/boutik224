import { CircleCheck, CircleSlash } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DAYS, type HoursApi } from '../shop/hours';
import { conakryDay, openStatus } from './openStatus';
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

/** « Ouvert maintenant » ou « Fermé maintenant », avec la prochaine échéance. */
export function ShopStatus({ hours }: { hours: HoursApi }) {
  const { t } = useTranslation();
  const status = openStatus(hours, useNow());
  if (!status) return null;

  const detail = () => {
    if (status.open) return t('publicShop.closesAt', { time: status.until });
    const { inDays, day, time } = status.next;
    if (inDays === 0) return t('publicShop.opensAt', { time });
    if (inDays === 1) return t('publicShop.opensTomorrow', { time });
    return t('publicShop.opensDay', { day: t(`shop.days.${day}`).toLowerCase(), time });
  };
  const Icon = status.open ? CircleCheck : CircleSlash;

  return (
    <p className={styles.status} data-open={status.open}>
      <Icon size={24} />
      <strong>{t(status.open ? 'publicShop.open' : 'publicShop.closed')}</strong>
      <span>{detail()}</span>
    </p>
  );
}

/** La semaine, jour courant mis en avant. Rien sans horaires renseignés. */
export function ShopWeek({ hours }: { hours: HoursApi }) {
  const { t } = useTranslation();
  const today = conakryDay(useNow());
  if (Object.keys(hours).length === 0) return null;
  return (
    <table className={styles.week}>
      <caption>{t('publicShop.hours')}</caption>
      <tbody>
        {DAYS.map((day) => (
          <tr key={day} data-today={day === today}>
            <th scope="row">
              {t(`shop.days.${day}`)}
              {day === today && <span> ({t('publicShop.today')})</span>}
            </th>
            <td>
              {hours[day]?.map(([start, end]) => `${start} – ${end}`).join(', ') ??
                t('shop.closedDay')}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
