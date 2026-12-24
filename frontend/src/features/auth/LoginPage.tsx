import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useRef, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { useForm, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { ApiError, messageFor, verifyMessageFor } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { PageSkeleton } from '../../components/layout/AppShell';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useLoginDestination, useRequestOtp, useVerifyOtp } from './authApi';
import { LateRequests, lateOutcome, type LateRequest } from './LateRequests';
import { ResendCode } from './ResendCode';
import { useSession } from './useSession';
import { VerifyBlockNotice } from './VerifyBlockNotice';
import { useVerifyBlock } from './verifyBlocks';

// Mêmes caractères que le backend ; 9 chiffres au moins pour un mobile guinéen. Le reste (préfixe,
// longueur exacte) est contrôlé par le serveur, qui fait foi.
const PHONE_CHARS = /^[\d\s().+-]+$/;
const PHONE_MIN_DIGITS = 9;

/** Message précis du serveur quand il refuse le numéro (400). */
function serverPhoneError(error: unknown): string | undefined {
  if (!(error instanceof ApiError) || error.code !== 'validation_error') return undefined;
  const first = (error.details.phone as unknown[] | undefined)?.[0];
  return typeof first === 'string' ? first : undefined;
}

interface PhoneStepProps {
  onSent: (phone: string) => void;
  /** La personne a déjà un code : on passe à la saisie sans en demander un (cela l'annulerait). */
  onHaveCode: (phone: string) => void;
  focusOnMount: boolean;
  /** La personne quitte l'étape alors qu'une demande de SMS n'a pas encore de réponse. */
  onLeavePending: (phone: string) => number;
  onLateSettled: (id: number, outcome: LateRequest['outcome']) => void;
}

function PhoneStep(props: PhoneStepProps) {
  const { onSent, onHaveCode, focusOnMount, onLeavePending, onLateSettled } = props;
  const { t } = useTranslation();
  const lateId = useRef<number | null>(null);
  // Rappel attaché à la mutation : il est appelé même après la disparition de cette étape.
  const request = useRequestOtp((error) => {
    if (lateId.current !== null) onLateSettled(lateId.current, lateOutcome(error));
  });
  const schema = z.object({
    phone: z
      .string()
      .trim()
      .min(1, t('auth.phone.required'))
      .refine(
        (value) =>
          value === '' ||
          (PHONE_CHARS.test(value) && value.replace(/\D/g, '').length >= PHONE_MIN_DIGITS),
        t('auth.phone.invalid'),
      ),
  });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const fieldError = form.formState.errors.phone?.message;
  const error =
    fieldError ??
    (request.error ? (serverPhoneError(request.error) ?? messageFor(request.error)) : undefined);
  const sendFailed =
    request.error && !(request.error instanceof ApiError && request.error.status === 400);
  const { verifyBlocks } = useServices();
  const typed = useWatch({ control: form.control, name: 'phone' }) ?? '';
  const { block, remaining, active } = useVerifyBlock(verifyBlocks, typed);
  const { setFocus } = form;
  useEffect(() => {
    if (focusOnMount) setFocus('phone');
  }, [focusOnMount, setFocus]);

  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(({ phone }) => {
        // Un SMS serait payé pour un code refusé.
        if (!active) request.mutate(phone, { onSuccess: () => onSent(phone) });
      })}
    >
      <p>{t('auth.phone.firstTime')}</p>
      <label htmlFor="phone">{t('auth.phone.label')}</label>
      <input
        id="phone"
        type="tel"
        inputMode="tel"
        autoComplete="tel"
        placeholder={t('auth.phone.hint')}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? 'phone-error phone-warning' : 'phone-warning'}
        {...form.register('phone', {
          // Pendant l'envoi, on garde le suivi de la demande partie.
          onChange: () => {
            if (!request.isPending) request.reset();
          },
        })}
      />
      {error && (
        <p id="phone-error" role="alert">
          {error}
        </p>
      )}
      <p id="phone-warning">{t('auth.phone.warning')}</p>
      {block && active && (
        <VerifyBlockNotice
          block={block}
          remaining={remaining}
          phoneHint={t('auth.block.phoneHint')}
        />
      )}
      <button
        type="submit"
        aria-describedby={active ? 'phone-warning verify-wait' : 'phone-warning'}
        disabled={request.isPending || active}
      >
        {request.isPending ? t('auth.phone.submitting') : t('auth.phone.submit')}
      </button>
      <p aria-live="polite">{sendFailed ? t('auth.phone.haveCodeHint') : ''}</p>
      <button
        type="button"
        onClick={form.handleSubmit(({ phone }) => {
          if (request.isPending) lateId.current = onLeavePending(request.variables);
          onHaveCode(phone);
        })}
      >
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
  // Après « J'ai déjà un code », un renvoi annulerait ce code : il faut le confirmer.
  const needsConfirmation = !smsRequested;
  const schema = z.object({ code: z.string().regex(/^\d{6}$/, t('auth.code.invalid')) });
  // Valeur par défaut : sans elle, `resetField` rend le champ `undefined` (message zod en anglais).
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { code: '' },
  });
  const { verifyBlocks } = useServices();
  const { block, remaining, active } = useVerifyBlock(verifyBlocks, phone);
  const locked = active && !block?.teamCode;
  // Le 429 de la vérification a son propre affichage, celui du blocage.
  const verifyError =
    verify.error instanceof ApiError && verify.error.status === 429 ? null : verify.error;
  // Sans demande de SMS, le serveur contrôle le numéro pour la première fois à la vérification.
  const numberError = serverPhoneError(verify.error);
  const error =
    form.formState.errors.code?.message ??
    (verifyError && !numberError ? verifyMessageFor(verifyError) : undefined) ??
    (resend.error && !active ? messageFor(resend.error) : undefined);
  let status = '';
  if (!active && resend.isSuccess) status = t('auth.code.resent');
  else if (block && !active) status = t('auth.block.over');
  const { setFocus } = form;
  useEffect(() => {
    setFocus('code');
  }, [setFocus]);
  // Au blocage, le bouton touché se désactive et perd le focus : on revient au champ.
  useEffect(() => {
    if (locked) setFocus('code');
  }, [locked, setFocus]);

  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(({ code }) => {
        if (locked) return;
        if (!resend.isPending) resend.reset();
        verify.mutate({ phone, code });
      })}
    >
      <p id="code-intro">
        {t(smsRequested ? 'auth.code.sentTo' : 'auth.code.enterFor', { phone })}
      </p>
      {numberError && (
        <p id="number-error" role="alert">
          {numberError} {t('auth.code.fixPhone')}
        </p>
      )}
      {/* En haut : loin de l'endroit touché à l'étape précédente (double toucher). */}
      <button
        type="button"
        aria-describedby={numberError ? 'number-error' : undefined}
        // Une réponse qui arriverait après le retour au numéro ouvrirait quand même la session.
        disabled={verify.isPending}
        onClick={onChangePhone}
      >
        {t('auth.code.changePhone')}
      </button>
      <label htmlFor="code">{t(smsRequested ? 'auth.code.label' : 'auth.code.directLabel')}</label>
      <input
        id="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? 'code-intro code-error' : 'code-intro'}
        {...form.register('code', {
          onChange: () => {
            if (!verify.isPending) verify.reset();
          },
        })}
      />
      {error && (
        <p id="code-error" role="alert">
          {error}
        </p>
      )}
      {block && active && <VerifyBlockNotice block={block} remaining={remaining} />}
      <button
        type="submit"
        aria-describedby={active ? 'verify-wait' : undefined}
        disabled={verify.isPending || locked}
      >
        {verify.isPending ? t('auth.code.submitting') : t('auth.code.submit')}
      </button>
      {/* Un code généré par l'équipe lève le blocage avant la fin du délai. */}
      {locked && (
        <button
          type="button"
          onClick={() => {
            verifyBlocks.allowTeamCode(phone);
            verify.reset();
            form.resetField('code');
            setFocus('code');
          }}
        >
          {t('auth.block.haveTeamCode')}
        </button>
      )}
      <ResendCode
        label={t(smsRequested ? 'auth.code.resend' : 'auth.code.requestNew')}
        needsConfirmation={needsConfirmation}
        disabled={resend.isPending || verify.isPending || active}
        onKeep={() => {
          // Le bouton de renvoi, désactivé, ne peut pas reprendre le focus.
          if (active) setFocus('code');
        }}
        onResend={() => {
          verify.reset();
          resend.mutate(phone);
          if (needsConfirmation) setFocus('code');
        }}
      />
      <p role="status">{status}</p>
    </form>
  );
}

export default function LoginPage() {
  const { t } = useTranslation();
  const { isAuthenticated, sessionExpired } = useSession();
  const destination = useLoginDestination();
  const stillOnPage = useStillOnPage();
  // Numéro et code restent en mémoire : ni URL, ni stockage.
  const [step, setStep] = useState<{ phone: string; smsRequested: boolean } | null>(null);
  const [cameBack, setCameBack] = useState(false);
  const [late, setLate] = useState<LateRequest[]>([]);
  const lastLateId = useRef(0);

  const leavePending = (phone: string) => {
    const id = ++lastLateId.current;
    setLate((list) => [...list, { id, phone, outcome: 'pending' }]);
    return id;
  };
  const settleLate = (id: number, outcome: LateRequest['outcome']) =>
    setLate((list) => list.map((item) => (item.id === id ? { ...item, outcome } : item)));

  // Une personne connectée ne reste jamais devant le formulaire ; si elle a déjà demandé une
  // autre page, encore en chargement, elle n'en est pas détournée.
  if (isAuthenticated) {
    return stillOnPage() ? <Navigate to={destination} replace /> : <PageSkeleton />;
  }

  return (
    <main>
      <h1>{t('auth.title')}</h1>
      {sessionExpired && <p role="status">{t('auth.sessionExpired')}</p>}
      <LateRequests requests={late} />
      {step === null ? (
        <PhoneStep
          focusOnMount={cameBack}
          onLeavePending={leavePending}
          onLateSettled={settleLate}
          onSent={(phone) => {
            // Un nouvel envoi abouti pour ce numéro rend les anciens avertissements sans objet.
            setLate((list) => list.filter((item) => item.phone !== phone));
            setStep({ phone, smsRequested: true });
          }}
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
