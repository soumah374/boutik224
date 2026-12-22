import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { ApiError, messageFor } from '../../api/errors';
import { useRequestOtp, useVerifyOtp } from './authApi';
import { useSession } from './useSession';

/** Message précis du serveur pour le champ téléphone (400), sinon message générique. */
function phoneErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code === 'validation_error') {
    const first = (error.details.phone as unknown[] | undefined)?.[0];
    if (typeof first === 'string') return first;
  }
  return messageFor(error);
}

interface PhoneStepProps {
  onSent: (phone: string) => void;
  /** La personne a déjà un code : on passe à la saisie sans en demander un (cela l'annulerait). */
  onHaveCode: (phone: string) => void;
  focusOnMount: boolean;
}

function PhoneStep({ onSent, onHaveCode, focusOnMount }: PhoneStepProps) {
  const { t } = useTranslation();
  const request = useRequestOtp();
  const schema = z.object({ phone: z.string().trim().min(1, t('auth.phone.required')) });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const fieldError = form.formState.errors.phone?.message;
  const error = fieldError ?? (request.error ? phoneErrorMessage(request.error) : undefined);
  const sendFailed =
    request.error && !(request.error instanceof ApiError && request.error.status === 400);
  const { setFocus } = form;
  useEffect(() => {
    if (focusOnMount) setFocus('phone');
  }, [focusOnMount, setFocus]);

  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(({ phone }) =>
        request.mutate(phone, { onSuccess: () => onSent(phone) }),
      )}
    >
      <label htmlFor="phone">{t('auth.phone.label')}</label>
      <input
        id="phone"
        type="tel"
        inputMode="tel"
        autoComplete="tel"
        placeholder={t('auth.phone.hint')}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? 'phone-error' : undefined}
        {...form.register('phone', { onChange: () => request.reset() })}
      />
      {error && (
        <p id="phone-error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={request.isPending}>
        {request.isPending ? t('auth.phone.submitting') : t('auth.phone.submit')}
      </button>
      {sendFailed && <p>{t('auth.phone.haveCodeHint')}</p>}
      <button type="button" onClick={form.handleSubmit(({ phone }) => onHaveCode(phone))}>
        {t('auth.phone.haveCode')}
      </button>
    </form>
  );
}

interface CodeStepProps {
  phone: string;
  /** Vrai si un SMS vient d'être demandé ; faux si la personne avait déjà un code. */
  smsRequested: boolean;
  onChangePhone: () => void;
}

function CodeStep({ phone, smsRequested, onChangePhone }: CodeStepProps) {
  const { t } = useTranslation();
  const verify = useVerifyOtp();
  const resend = useRequestOtp();
  const schema = z.object({ code: z.string().regex(/^\d{6}$/, t('auth.code.invalid')) });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const error =
    form.formState.errors.code?.message ??
    // Sans demande de SMS, le serveur contrôle le numéro pour la première fois ici.
    (verify.error ? phoneErrorMessage(verify.error) : undefined) ??
    (resend.error ? messageFor(resend.error) : undefined);
  const { setFocus } = form;
  useEffect(() => {
    setFocus('code');
  }, [setFocus]);

  return (
    <form noValidate onSubmit={form.handleSubmit(({ code }) => verify.mutate({ phone, code }))}>
      <p id="code-intro">
        {t(smsRequested ? 'auth.code.sentTo' : 'auth.code.enterFor', { phone })}
      </p>
      <label htmlFor="code">{t(smsRequested ? 'auth.code.label' : 'auth.code.directLabel')}</label>
      <input
        id="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? 'code-intro code-error' : 'code-intro'}
        {...form.register('code', { onChange: () => verify.reset() })}
      />
      {error && (
        <p id="code-error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={verify.isPending}>
        {verify.isPending ? t('auth.code.submitting') : t('auth.code.submit')}
      </button>
      <p id="resend-warning">{t('auth.code.resendWarning')}</p>
      <button
        type="button"
        aria-describedby="resend-warning"
        disabled={resend.isPending}
        onClick={() => {
          verify.reset();
          resend.mutate(phone);
        }}
      >
        {t(smsRequested ? 'auth.code.resend' : 'auth.code.requestNew')}
      </button>
      <p role="status">{resend.isSuccess ? t('auth.code.resent') : ''}</p>
      <button type="button" onClick={onChangePhone}>
        {t('auth.code.changePhone')}
      </button>
    </form>
  );
}

export default function LoginPage() {
  const { t } = useTranslation();
  const { sessionExpired } = useSession();
  // Numéro et code restent en mémoire : ni URL, ni stockage.
  const [step, setStep] = useState<{ phone: string; smsRequested: boolean } | null>(null);
  const [cameBack, setCameBack] = useState(false);

  return (
    <main>
      <h1>{t('auth.title')}</h1>
      {sessionExpired && <p role="status">{t('auth.sessionExpired')}</p>}
      {step === null ? (
        <PhoneStep
          focusOnMount={cameBack}
          onSent={(phone) => setStep({ phone, smsRequested: true })}
          onHaveCode={(phone) => setStep({ phone, smsRequested: false })}
        />
      ) : (
        <CodeStep
          {...step}
          onChangePhone={() => {
            setCameBack(true);
            setStep(null);
          }}
        />
      )}
    </main>
  );
}
