import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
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

function PhoneStep({ onSent }: { onSent: (phone: string) => void }) {
  const { t } = useTranslation();
  const request = useRequestOtp();
  const schema = z.object({ phone: z.string().trim().min(1, t('auth.phone.required')) });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const fieldError = form.formState.errors.phone?.message;
  const error = fieldError ?? (request.error ? phoneErrorMessage(request.error) : undefined);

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
        {...form.register('phone', { onChange: () => request.reset() })}
      />
      {error && <p role="alert">{error}</p>}
      <button type="submit" disabled={request.isPending}>
        {request.isPending ? t('auth.phone.submitting') : t('auth.phone.submit')}
      </button>
    </form>
  );
}

function CodeStep({ phone, onChangePhone }: { phone: string; onChangePhone: () => void }) {
  const { t } = useTranslation();
  const verify = useVerifyOtp();
  const resend = useRequestOtp();
  const schema = z.object({ code: z.string().regex(/^\d{6}$/, t('auth.code.invalid')) });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const error =
    form.formState.errors.code?.message ??
    (verify.error ? messageFor(verify.error) : undefined) ??
    (resend.error ? messageFor(resend.error) : undefined);

  return (
    <form noValidate onSubmit={form.handleSubmit(({ code }) => verify.mutate({ phone, code }))}>
      <p>{t('auth.code.sentTo', { phone })}</p>
      <label htmlFor="code">{t('auth.code.label')}</label>
      <input
        id="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        aria-invalid={error ? true : undefined}
        {...form.register('code', { onChange: () => verify.reset() })}
      />
      {error && <p role="alert">{error}</p>}
      <button type="submit" disabled={verify.isPending}>
        {verify.isPending ? t('auth.code.submitting') : t('auth.code.submit')}
      </button>
      <button type="button" disabled={resend.isPending} onClick={() => resend.mutate(phone)}>
        {t('auth.code.resend')}
      </button>
      <button type="button" onClick={onChangePhone}>
        {t('auth.code.changePhone')}
      </button>
    </form>
  );
}

export default function LoginPage() {
  const { t } = useTranslation();
  const { sessionExpired } = useSession();
  const [phone, setPhone] = useState<string | null>(null);

  return (
    <main>
      <h1>{t('auth.title')}</h1>
      {sessionExpired && <p role="status">{t('auth.sessionExpired')}</p>}
      {phone === null ? (
        <PhoneStep onSent={setPhone} />
      ) : (
        <CodeStep phone={phone} onChangePhone={() => setPhone(null)} />
      )}
    </main>
  );
}
