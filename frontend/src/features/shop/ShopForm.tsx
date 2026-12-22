import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { HoursEditor } from './HoursEditor';
import { validateHours, type Day } from './hours';
import type { Commune, Trade } from './referentialsApi';
import {
  MAX_TRADES,
  buildSchema,
  describeSubmitError,
  type FieldName,
  type ShopFormValues,
} from './formModel';

interface Props {
  initial: ShopFormValues;
  communes: Commune[];
  trades: Trade[];
  submitLabel: string;
  pendingLabel: string;
  /** Envoie la saisie ; lève l'erreur de l'API, ou renvoie un message d'information. */
  onSubmit: (values: ShopFormValues) => Promise<string | void>;
}

const roundCoordinate = (n: number) => String(Math.round(n * 1e6) / 1e6);

function FieldError({ id, message }: { id: string; message: string | undefined }) {
  return message ? (
    <p id={id} className="field-error">
      {message}
    </p>
  ) : null;
}

export function ShopForm({
  initial,
  communes,
  trades,
  submitLabel,
  pendingLabel,
  onSubmit,
}: Props) {
  const { t } = useTranslation();
  const schema = useMemo(() => buildSchema(t), [t]);
  const form = useForm<ShopFormValues>({
    defaultValues: initial,
    resolver: zodResolver(schema),
    shouldFocusError: false,
  });
  const { register, control, setValue, setError, watch, formState } = form;
  const errors = formState.errors;

  const formRef = useRef<HTMLFormElement>(null);
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [banner, setBanner] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const needsFocus = useRef(false);
  const [, forceRender] = useState(0);
  const [pending, setPending] = useState(false);
  const [serverHoursDay, setServerHoursDay] = useState<Day>();
  const [geoError, setGeoError] = useState<string>();

  const commune = watch('commune');
  const hours = watch('hours');
  const quartiers = communes.find((c) => c.code === commune)?.quartiers ?? [];
  const canLocate = typeof navigator !== 'undefined' && Boolean(navigator.geolocation);

  // Après un échec, le focus va au premier champ en erreur (ordre du document), sinon au message.
  // On attend que les erreurs soient affichées : le drapeau est consommé au rendu qui les contient.
  useEffect(() => {
    if (!needsFocus.current) return;
    const target =
      formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]') ?? bannerRef.current;
    if (target) {
      needsFocus.current = false;
      target.focus();
    }
  });

  const submit = form.handleSubmit(
    async (values) => {
      setBanner(undefined);
      setNotice(undefined);
      setPending(true);
      try {
        setNotice((await onSubmit(values)) || undefined);
      } catch (error) {
        const problem = describeSubmitError(error, t, messageFor);
        for (const [name, message] of Object.entries(problem.fields)) {
          setError(name as FieldName, { type: 'server', message });
        }
        setServerHoursDay(problem.hoursDay);
        setBanner(problem.banner);
        needsFocus.current = true;
      } finally {
        setPending(false);
      }
    },
    () => {
      needsFocus.current = true;
      forceRender((n) => n + 1);
    },
  );

  const locate = () => {
    setGeoError(undefined);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setValue('lat', roundCoordinate(coords.latitude), { shouldDirty: true });
        setValue('lng', roundCoordinate(coords.longitude), { shouldDirty: true });
      },
      (error) => setGeoError(t(error.code === 1 ? 'shop.form.geo.denied' : 'shop.form.geo.failed')),
      { timeout: 15_000, maximumAge: 60_000 },
    );
  };

  const invalidProps = (name: FieldName) =>
    errors[name]
      ? ({ 'aria-invalid': true, 'aria-describedby': `${name}-error` } as const)
      : ({} as const);
  const message = (name: FieldName) => errors[name]?.message as string | undefined;
  const hoursErrorDay = errors.hours
    ? (validateHours(hours)?.day ?? serverHoursDay ?? 'mon')
    : undefined;

  return (
    <form ref={formRef} noValidate onSubmit={(e) => void submit(e)}>
      {banner && (
        <p ref={bannerRef} role="alert" tabIndex={-1}>
          {banner}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}

      <label htmlFor="name">{t('shop.form.name.label')}</label>
      <input
        id="name"
        autoComplete="organization"
        maxLength={100}
        {...register('name')}
        {...invalidProps('name')}
      />
      <FieldError id="name-error" message={message('name')} />

      <fieldset>
        <legend>{t('shop.form.trades.legend', { max: MAX_TRADES })}</legend>
        <Controller
          control={control}
          name="trades"
          render={({ field }) => (
            <>
              {trades.map((trade, index) => {
                const checked = field.value.includes(trade.code);
                return (
                  <label key={trade.code} className="choice">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!checked && field.value.length >= MAX_TRADES}
                      onChange={() =>
                        field.onChange(
                          checked
                            ? field.value.filter((c) => c !== trade.code)
                            : [...field.value, trade.code],
                        )
                      }
                      {...(index === 0 ? invalidProps('trades') : {})}
                    />
                    {trade.name}
                  </label>
                );
              })}
            </>
          )}
        />
        <FieldError id="trades-error" message={message('trades')} />
      </fieldset>

      <label htmlFor="commune">{t('shop.form.commune.label')}</label>
      <select id="commune" {...register('commune', { onChange: () => setValue('quartier', '') })}>
        <option value="">{t('shop.form.commune.placeholder')}</option>
        {communes.map((c) => (
          <option key={c.code} value={c.code}>
            {c.name}
          </option>
        ))}
      </select>

      <label htmlFor="quartier">{t('shop.form.quartier.label')}</label>
      <select
        id="quartier"
        disabled={!commune}
        {...register('quartier')}
        {...invalidProps('quartier')}
      >
        <option value="">{t('shop.form.quartier.placeholder')}</option>
        {quartiers.map((q) => (
          <option key={q.code} value={q.code}>
            {q.name}
          </option>
        ))}
      </select>
      <FieldError id="quartier-error" message={message('quartier')} />

      <fieldset>
        <legend>{t('shop.form.position')}</legend>
        {canLocate && (
          <button type="button" onClick={locate}>
            {t('shop.form.geo.use')}
          </button>
        )}
        {geoError && <p role="alert">{geoError}</p>}
        <label htmlFor="lat">{t('shop.form.lat.label')}</label>
        <input
          id="lat"
          inputMode="decimal"
          placeholder="9.5092"
          {...register('lat')}
          {...invalidProps('lat')}
        />
        <FieldError id="lat-error" message={message('lat')} />
        <label htmlFor="lng">{t('shop.form.lng.label')}</label>
        <input
          id="lng"
          inputMode="decimal"
          placeholder="-13.7122"
          {...register('lng')}
          {...invalidProps('lng')}
        />
        <FieldError id="lng-error" message={message('lng')} />
      </fieldset>

      <fieldset>
        <legend>{t('shop.fields.hours')}</legend>
        <Controller
          control={control}
          name="hours"
          render={({ field }) => (
            <HoursEditor
              value={field.value}
              onChange={field.onChange}
              errorDay={hoursErrorDay}
              errorId="hours-error"
            />
          )}
        />
        <FieldError id="hours-error" message={message('hours')} />
      </fieldset>

      <label htmlFor="phone">{t('shop.form.phone.label')}</label>
      <input
        id="phone"
        type="tel"
        inputMode="tel"
        autoComplete="tel"
        {...register('phone')}
        {...invalidProps('phone')}
      />
      <FieldError id="phone-error" message={message('phone')} />

      <label htmlFor="whatsapp">{t('shop.form.whatsapp.label')}</label>
      <input
        id="whatsapp"
        type="tel"
        inputMode="tel"
        {...register('whatsapp')}
        {...invalidProps('whatsapp')}
      />
      <FieldError id="whatsapp-error" message={message('whatsapp')} />

      <button type="submit" disabled={pending}>
        {pending ? pendingLabel : submitLabel}
      </button>
    </form>
  );
}
