import { zodResolver } from '@hookform/resolvers/zod';
import { KeyRound, LogIn, MessageSquare } from 'lucide-react';
import { useEffect, useRef, type MutableRefObject } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { ApiError, messageFor } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { Button } from '../../components/ui/Button';
import { PhoneField } from '../../components/ui/PhoneField';
import { sendOutcome, useRequestOtp } from './authApi';
import { lateOutcome, type LateRequest } from './LateRequests';
import styles from './Login.module.css';
import { serverPhoneError } from './serverPhoneError';
import { SmsWaitNotice } from './SmsWaitNotice';
import { useHelpTrouble } from './useHelpTrouble';
import { useSmsPending } from './useSmsChallenge';
import { useSmsWait } from './useSmsWait';
import { VerifyBlockNotice } from './VerifyBlockNotice';
import { useVerifyBlock } from './verifyBlocks';

// Mêmes caractères que le backend ; 9 chiffres au moins pour un mobile guinéen. Le reste (préfixe,
// longueur exacte) est contrôlé par le serveur, qui fait foi.
const PHONE_CHARS = /^[\d\s().+-]+$/;
const PHONE_MIN_DIGITS = 9;

interface PhoneStepProps {
  onSent: (phone: string) => void;
  /** Un SMS déjà demandé : on passe à la saisie de son code sans en demander un autre. */
  onResume: (phone: string) => void;
  /** La personne a un code donné par l'équipe. */
  onTeamCode: (phone: string) => void;
  focusOnMount: boolean;
  /** Saisie du numéro, gardée par `LoginPage`. */
  draft: MutableRefObject<string>;
  onTrouble: (anchor: string | undefined) => void;
  /** La personne quitte l'étape alors qu'une demande de SMS n'a pas encore de réponse. */
  onLeavePending: (phone: string) => number;
  onLateSettled: (id: number, outcome: LateRequest['outcome']) => void;
}

export function PhoneStep(props: PhoneStepProps) {
  const { onSent, onResume, onTeamCode, focusOnMount, onLeavePending, onLateSettled } = props;
  const { draft, onTrouble } = props;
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
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { phone: draft.current },
  });
  const fieldError = form.formState.errors.phone?.message;
  // Sans réponse, un SMS peut arriver : sans identifiant, son code ne servira pas.
  const lost = request.error && sendOutcome(request.error) === 'unknown';
  const requestError =
    request.error && (serverPhoneError(request.error) ?? messageFor(request.error));
  const error =
    fieldError ??
    (requestError && lost ? `${requestError} ${t('auth.sms.lost')}` : (requestError ?? undefined));
  const sendFailed =
    request.error && !(request.error instanceof ApiError && request.error.status === 400);
  const { verifyBlocks, smsChallenges } = useServices();
  const typed = useWatch({ control: form.control, name: 'phone' });
  const { block, remaining, active } = useVerifyBlock(verifyBlocks, typed, 'sms');
  const resumable = useSmsPending(typed);
  const wait = useSmsWait(typed);
  useHelpTrouble(onTrouble, Boolean(block && active), request.error);
  const { setFocus } = form;
  useEffect(() => {
    if (focusOnMount) setFocus('phone');
  }, [focusOnMount, setFocus]);

  const send = form.handleSubmit(({ phone }) => {
    // Un SMS serait payé pour un code refusé.
    if (!active) request.send(phone, () => onSent(phone));
  });
  const resume = form.handleSubmit(({ phone }) => onResume(phone));

  return (
    <form className={styles.form} noValidate onSubmit={resumable ? resume : send}>
      <p className={styles.muted}>{t('auth.phone.firstTime')}</p>
      <Controller
        control={form.control}
        name="phone"
        render={({ field }) => (
          <PhoneField
            {...field}
            label={t('auth.phone.label')}
            placeholder={t('auth.phone.hint')}
            error={error}
            announce="alert"
            onChange={(value) => {
              field.onChange(value);
              draft.current = value;
              // Pendant l'envoi, on garde le suivi de la demande partie.
              if (!request.isPending) request.reset();
            }}
          />
        )}
      />
      {block && active && (
        <VerifyBlockNotice
          block={block}
          remaining={remaining}
          path="sms"
          hint={t('auth.block.phoneHint')}
        />
      )}
      {resumable && (
        <>
          <p id="resume-hint">{t('auth.phone.resumeHint')}</p>
          <Button icon={LogIn} type="submit" aria-describedby="resume-hint">
            {t('auth.phone.resume')}
          </Button>
        </>
      )}
      <Button
        key="send"
        variant={resumable ? 'secondary' : 'primary'}
        icon={MessageSquare}
        type={resumable ? 'button' : 'submit'}
        aria-describedby={
          [active && 'verify-wait', wait.held && 'sms-wait'].filter(Boolean).join(' ') || undefined
        }
        disabled={request.isPending || active || wait.held}
        onClick={resumable ? send : undefined}
      >
        {request.isPending
          ? t('auth.phone.submitting')
          : t(resumable ? 'auth.phone.newCode' : 'auth.phone.submit')}
      </Button>
      <SmsWaitNotice seconds={wait.seconds} busy={wait.busy && !request.isPending} />
      <p aria-live="polite">{sendFailed ? t('auth.phone.haveCodeHint') : ''}</p>
      <Button
        variant="secondary"
        icon={KeyRound}
        type="button"
        onClick={form.handleSubmit(({ phone }) => {
          if (request.isPending) lateId.current = onLeavePending(request.variables.phone);
          smsChallenges.keepOnly(phone);
          onTeamCode(phone);
        })}
      >
        {t('auth.phone.haveCode')}
      </Button>
    </form>
  );
}
