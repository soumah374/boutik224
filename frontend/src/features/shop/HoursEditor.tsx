import { Plus, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { DAYS, MAX_RANGES_PER_DAY, type Day, type HoursForm } from './hours';
import shop from './Shop.module.css';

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
          <div key={day} className={shop.day}>
            <p className={shop.dayName}>
              <strong>{dayLabel}</strong>
              {ranges.length === 0 && <span>{t('shop.closedDay')}</span>}
            </p>
            {ranges.map((range, index) => {
              const n = index + 1;
              const of = t('shop.form.hours.of', { day: dayLabel, n });
              const first = dayHasError && index === 0;
              return (
                <div key={index} className={shop.range}>
                  <div className={shop.time}>
                    <label htmlFor={`${day}-${n}-start`}>
                      <span className="sr-only">{of}</span>
                      <span>{t('shop.form.hours.open')}</span>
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
                  </div>
                  <div className={shop.time}>
                    <label htmlFor={`${day}-${n}-end`}>
                      <span className="sr-only">{of}</span>
                      <span>{t('shop.form.hours.close')}</span>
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
                  </div>
                  <Button
                    variant="quiet"
                    icon={Trash2}
                    className={shop.remove}
                    aria-label={t('shop.form.hours.remove', { day: dayLower, n })}
                    onClick={() =>
                      update(
                        day,
                        ranges.filter((_, i) => i !== index),
                      )
                    }
                  >
                    {t('shop.form.hours.removeShort')}
                  </Button>
                </div>
              );
            })}
            <Button
              variant="secondary"
              icon={Plus}
              aria-label={t('shop.form.hours.add', { day: dayLower })}
              disabled={ranges.length >= MAX_RANGES_PER_DAY}
              onClick={() => update(day, [...ranges, { start: '', end: '' }])}
              {...(dayHasError && ranges.length === 0 ? errorProps : {})}
            >
              {t('shop.form.hours.addShort')}
            </Button>
          </div>
        );
      })}
    </>
  );
}
