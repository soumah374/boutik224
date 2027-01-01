import { zodResolver } from '@hookform/resolvers/zod';
import { LocateFixed, Save } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor } from '../../api/errors';
import { LegalLinks } from '../../components/layout/LegalLinks';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import { FieldMessage } from '../../components/ui/FieldMessage';
import styles from '../../components/ui/Panels.module.css';
import { PhoneField } from '../../components/ui/PhoneField';
import { TextArea } from '../../components/ui/TextArea';
import { TextField } from '../../components/ui/TextField';
import { HoursEditor } from './HoursEditor';
import { PublicInfo } from './PresentActivity';
import { validateHours, type Day } from './hours';
import type { Commune, Trade } from './referentialsApi';
import { communeChoices, NOTHING_HELD, tradeChoices, type Held } from './formChoices';
import { useShopDraft } from './shopDraft';
import {
  MAX_DESCRIPTION_LENGTH,
  MAX_TRADES,
  buildSchema,
  describeSubmitError,
  type FieldName,
  type ShopFormValues,
} from './formModel';
import shop from './Shop.module.css';

interface Props {
  initial: ShopFormValues;
  communes: Commune[];
  trades: Trade[];
  /** Ce que la vitrine détient déjà, pour montrer ce qui n'est plus au référentiel. */
  held?: Held;
  submitLabel: string;
  pendingLabel: string;
  /** Demande l'accord de la personne qui devient professionnelle. */
  askConsent?: boolean;
  /** Message d'une erreur qui ne concerne aucun champ. */
  errorMessage?: (error: unknown) => string;
  /** Ce qui est en cours, dit près du bouton. */
  status?: string;
  /** Sous le message d'erreur : de quoi le résoudre. */
  bannerExtra?: ReactNode;
  /** Envoie la saisie ; lève l'erreur de l'API, ou renvoie un message d'information. */
  onSubmit: (values: ShopFormValues) => Promise<string | void>;
}

const roundCoordinate = (n: number) => String(Math.round(n * 1e6) / 1e6);

export function ShopForm({
  initial,
  communes,
  trades,
  held = NOTHING_HELD,
  submitLabel,
  pendingLabel,
  onSubmit,
  askConsent = false,
  errorMessage = messageFor,
  status,
  bannerExtra,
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

  const draft = useShopDraft();
  useEffect(() => {
    const { unsubscribe } = watch(() => void (draft.typed = true));
    return () => {
      unsubscribe();
      draft.typed = false;
    };
  }, [watch, draft]);

  const formRef = useRef<HTMLFormElement>(null);
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [banner, setBanner] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const needsFocus = useRef(false);
  /** Des champs sont en erreur : leurs messages arrivent après ceux de ce composant. */
  const awaitsFields = useRef(false);
  const [agreed, setAgreed] = useState(false);
  const [consentMissing, setConsentMissing] = useState(false);
  const [, forceRender] = useState(0);
  const [pending, setPending] = useState(false);
  const [serverHoursDay, setServerHoursDay] = useState<Day>();
  const [geoError, setGeoError] = useState<string>();

  const commune = watch('commune');
  const quartier = watch('quartier');
  const hours = watch('hours');
  const places = communeChoices(communes, held, initial, { commune, quartier });
  const chosenCommune = places.find((c) => c.code === commune);
  const quartiers = chosenCommune?.quartiers ?? [];
  const retiredPlace = {
    commune: Boolean(chosenCommune?.retired),
    quartier: Boolean(quartiers.find((q) => q.code === quartier)?.retired),
  };
  const choiceName = (choice: { name: string; retired: boolean }, gender: 'm' | 'f' = 'm') =>
    choice.retired ? t(`shop.form.retired.${gender}`, { name: choice.name }) : choice.name;
  const canLocate = typeof navigator !== 'undefined' && Boolean(navigator.geolocation);

  // Après un échec, le focus va au premier champ en erreur (ordre du document), sinon au message.
  // On attend que les erreurs soient affichées : le drapeau est consommé au rendu qui les contient.
  useEffect(() => {
    if (!needsFocus.current) return;
    if (awaitsFields.current && Object.keys(errors).length === 0) return;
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
      awaitsFields.current = false;
      if (askConsent && !agreed) {
        setConsentMissing(true);
        needsFocus.current = true;
        return;
      }
      setPending(true);
      try {
        setNotice((await onSubmit(values)) || undefined);
      } catch (error) {
        const problem = describeSubmitError(error, t, errorMessage);
        for (const [name, message] of Object.entries(problem.fields)) {
          setError(name as FieldName, { type: 'server', message });
        }
        setServerHoursDay(problem.hoursDay);
        setBanner(problem.banner);
        needsFocus.current = true;
        // Le texte de la case a changé : l'accord donné ne vaut plus.
        if (error instanceof ApiError && error.code === 'legal_version_outdated') setAgreed(false);
      } finally {
        setPending(false);
      }
    },
    () => {
      if (askConsent && !agreed) setConsentMissing(true);
      awaitsFields.current = true;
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

  /** Erreur du champ et, pour un choix désactivé, la règle qui le concerne. */
  const describedProps = (name: FieldName, noteId?: string) => {
    const ids = [errors[name] && `${name}-error`, noteId].filter(Boolean).join(' ');
    return {
      ...(errors[name] && { 'aria-invalid': true }),
      ...(ids && { 'aria-describedby': ids }),
    };
  };
  const message = (name: FieldName) => errors[name]?.message as string | undefined;
  const hoursErrorDay = errors.hours
    ? (validateHours(hours)?.day ?? serverHoursDay ?? 'mon')
    : undefined;

  return (
    <form ref={formRef} className={styles.column} noValidate onSubmit={(e) => void submit(e)}>
      {banner && (
        <p ref={bannerRef} role="alert" tabIndex={-1} className={shop.banner}>
          {banner}
        </p>
      )}
      {banner && bannerExtra}
      <section className={cx(styles.card, shop.section)} aria-labelledby="shop-activity">
        <h2 id="shop-activity">{t('shop.form.sections.activity')}</h2>
        <TextField
          id="name"
          label={t('shop.form.name.label')}
          error={message('name')}
          announce={false}
          autoComplete="organization"
          maxLength={100}
          {...register('name')}
        />
        {/* Pas de `maxLength` : un texte collé serait coupé sans le dire. */}
        <TextArea
          id="description"
          rows={6}
          label={t('shop.form.description.label')}
          hint={t('shop.form.description.hint', { max: MAX_DESCRIPTION_LENGTH })}
          error={message('description')}
          announce={false}
          {...register('description')}
        />

        <fieldset className={shop.group}>
          <legend>{t('shop.form.trades.legend', { max: MAX_TRADES })}</legend>
          <Controller
            control={control}
            name="trades"
            render={({ field }) => {
              const choices = tradeChoices(trades, held, initial.trades, field.value);
              return (
                <>
                  <div className={shop.choices}>
                    {choices.map((trade, index) => {
                      const checked = field.value.includes(trade.code);
                      const noteId = trade.retired ? 'trades-retired' : undefined;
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
                            {...(index === 0 ? describedProps('trades', noteId) : {})}
                            {...(index > 0 && noteId && { 'aria-describedby': noteId })}
                          />
                          {choiceName(trade)}
                        </label>
                      );
                    })}
                  </div>
                  {choices.some((trade) => trade.retired) && (
                    <p id="trades-retired" className={shop.retired}>
                      {t('shop.form.retired.trade')}
                    </p>
                  )}
                </>
              );
            }}
          />
          <FieldMessage id="trades-error" error={message('trades')} announce={false} />
        </fieldset>
      </section>
      <section className={cx(styles.card, shop.section)} aria-labelledby="shop-place">
        <h2 id="shop-place">{t('shop.form.sections.place')}</h2>
        <div className={shop.pair}>
          <div className={shop.field}>
            <label htmlFor="commune">{t('shop.form.commune.label')}</label>
            <select
              id="commune"
              {...register('commune', { onChange: () => setValue('quartier', '') })}
              {...(retiredPlace.commune && { 'aria-describedby': 'place-retired' })}
            >
              <option value="">{t('shop.form.commune.placeholder')}</option>
              {places.map((c) => (
                <option key={c.code} value={c.code}>
                  {choiceName(c, 'f')}
                </option>
              ))}
            </select>
          </div>
          <div className={shop.field}>
            <label htmlFor="quartier">{t('shop.form.quartier.label')}</label>
            <select
              id="quartier"
              disabled={!commune}
              {...register('quartier')}
              {...describedProps('quartier', retiredPlace.quartier ? 'place-retired' : undefined)}
            >
              <option value="">{t('shop.form.quartier.placeholder')}</option>
              {quartiers.map((q) => (
                <option key={q.code} value={q.code}>
                  {choiceName(q)}
                </option>
              ))}
            </select>
            <FieldMessage id="quartier-error" error={message('quartier')} announce={false} />
          </div>
        </div>
        {(retiredPlace.commune || retiredPlace.quartier) && (
          <p id="place-retired" className={shop.retired}>
            {t('shop.form.retired.place')}
          </p>
        )}

        <fieldset className={shop.group}>
          <legend>{t('shop.form.position')}</legend>
          {canLocate && (
            <Button variant="secondary" icon={LocateFixed} onClick={locate}>
              {t('shop.form.geo.use')}
            </Button>
          )}
          {geoError && <p role="alert">{geoError}</p>}
          <div className={shop.pair}>
            <TextField
              id="lat"
              label={t('shop.form.lat.label')}
              error={message('lat')}
              announce={false}
              inputMode="decimal"
              placeholder="9.5092"
              {...register('lat')}
            />

            <TextField
              id="lng"
              label={t('shop.form.lng.label')}
              error={message('lng')}
              announce={false}
              inputMode="decimal"
              placeholder="-13.7122"
              {...register('lng')}
            />
          </div>
        </fieldset>
      </section>
      <section className={cx(styles.card, shop.section)} aria-labelledby="shop-form-hours">
        <h2 id="shop-form-hours">{t('shop.fields.hours')}</h2>
        <FieldMessage id="hours-error" error={message('hours')} announce={false} />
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
      </section>
      <section className={cx(styles.card, shop.section)} aria-labelledby="shop-contact">
        <h2 id="shop-contact">{t('shop.form.sections.contact')}</h2>
        <div className={shop.pair}>
          <Controller
            control={control}
            name="phone"
            render={({ field }) => (
              <PhoneField
                {...field}
                id="phone"
                label={t('shop.form.phone.label')}
                error={message('phone')}
                announce={false}
              />
            )}
          />
          <Controller
            control={control}
            name="whatsapp"
            render={({ field }) => (
              <PhoneField
                {...field}
                id="whatsapp"
                label={t('shop.form.whatsapp.label')}
                error={message('whatsapp')}
                announce={false}
              />
            )}
          />
        </div>
      </section>
      {askConsent && (
        <div className={shop.consent}>
          <div id="consent-text">
            <PublicInfo />
          </div>
          {/* Avant la case : on lit, puis on accepte, et « Créer » suit la case au clavier. */}
          <LegalLinks newWindow className={shop.legal} />
          <label className="choice">
            <input
              type="checkbox"
              checked={agreed}
              onChange={(event) => {
                setAgreed(event.target.checked);
                setConsentMissing(false);
              }}
              required
              aria-required="true"
              aria-invalid={consentMissing || undefined}
              aria-describedby={consentMissing ? 'consent-text consent-error' : 'consent-text'}
            />
            {t('shop.present.consent')}
          </label>
          <FieldMessage
            id="consent-error"
            error={consentMissing ? t('shop.present.consentRequired') : undefined}
            announce={false}
          />
        </div>
      )}
      {(status ?? notice) && <p role="status">{status ?? notice}</p>}
      <Button icon={Save} type="submit" className={shop.submit} disabled={pending}>
        {pending ? pendingLabel : submitLabel}
      </Button>
    </form>
  );
}
