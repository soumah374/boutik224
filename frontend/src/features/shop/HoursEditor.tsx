import { useTranslation } from 'react-i18next';
import { DAYS, MAX_RANGES_PER_DAY, type Day, type HoursForm } from './hours';

interface Props {
  value: HoursForm;
  onChange: (next: HoursForm) => void;
  /** Jour dont la première saisie porte l'erreur (aria-invalid) et message associé. */
  errorDay?: Day | undefined;
  errorId?: string | undefined;
}

export function HoursEditor({ value, onChange, errorDay, errorId }: Props) {
  const { t } = useTranslation();
  const update = (day: Day, ranges: HoursForm[Day]) => onChange({ ...value, [day]: ranges });
  const errorProps = { 'aria-invalid': true as const, 'aria-describedby': errorId };

  return (
    <>
      {DAYS.map((day) => {
        const ranges = value[day];
        const dayLabel = t(`shop.days.${day}`);
        const dayLower = dayLabel.toLowerCase();
        const dayHasError = errorDay === day;
        return (
          <div key={day} className="hours-day">
            <p className="day-name">
              <strong>{dayLabel}</strong>
            </p>
            {ranges.length === 0 && <p>{t('shop.closedDay')}</p>}
            {ranges.map((range, index) => {
              const n = index + 1;
              const first = dayHasError && index === 0;
              return (
                <div key={index} className="hours-range">
                  <label htmlFor={`${day}-${n}-start`}>
                    {t('shop.form.hours.open', { day: dayLabel, n })}
                  </label>
                  <input
                    id={`${day}-${n}-start`}
                    type="time"
                    value={range.start}
                    onChange={(e) =>
                      update(
                        day,
                        ranges.map((r, i) => (i === index ? { ...r, start: e.target.value } : r)),
                      )
                    }
                    {...(first ? errorProps : {})}
                  />
                  <label htmlFor={`${day}-${n}-end`}>
                    {t('shop.form.hours.close', { day: dayLabel, n })}
                  </label>
                  <input
                    id={`${day}-${n}-end`}
                    type="time"
                    value={range.end}
                    onChange={(e) =>
                      update(
                        day,
                        ranges.map((r, i) => (i === index ? { ...r, end: e.target.value } : r)),
                      )
                    }
                  />
                  <button
                    type="button"
                    onClick={() =>
                      update(
                        day,
                        ranges.filter((_, i) => i !== index),
                      )
                    }
                  >
                    {t('shop.form.hours.remove', { day: dayLower, n })}
                  </button>
                </div>
              );
            })}
            <button
              type="button"
              disabled={ranges.length >= MAX_RANGES_PER_DAY}
              onClick={() => update(day, [...ranges, { start: '', end: '' }])}
              {...(dayHasError && ranges.length === 0 ? errorProps : {})}
            >
              {t('shop.form.hours.add', { day: dayLower })}
            </button>
          </div>
        );
      })}
    </>
  );
}
