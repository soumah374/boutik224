import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowLeft, KeyRound, LogIn, MessageSquare, RotateCw } from 'lucide-react';
import { useEffect } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { ApiError, messageFor, verifyMessageFor } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { Button } from '../../components/ui/Button';
import { OtpInput } from '../../components/ui/OtpInput';
import { formatPhone } from '../../lib/phone';
import { useRequestOtp, useVerifyOtp } from './authApi';
import styles from './Login.module.css';
import { serverPhoneError } from './serverPhoneError';
import { SmsWaitNotice } from './SmsWaitNotice';
import { useSmsPending } from './useSmsChallenge';
import { useSmsWait } from './useSmsWait';
import { VerifyBlockNotice } from './VerifyBlockNotice';
import { useVerifyBlock, type CodePath } from './verifyBlocks';

interface CodeStepProps {
  phone: string;
  path: CodePath;
  onChangePhone: () => void;
  onSwitch: (path: CodePath) => void;
}

export function CodeStep(props: CodeStepProps) {
  const { phone, path, onChangePhone, onSwitch } = props;
  const { t } = useTranslation();
  const sms = path === 'sms';
  const verify = useVerifyOtp();
  const request = useRequestOtp();
  const smsPending = useSmsPending(phone);
  const wait = useSmsWait(phone);
  const schema = z.object({ code: z.string().regex(/^\d{6}$/, t('auth.code.invalid')) });
  // Valeur par défaut : sans elle, `resetField` rend le champ `undefined` (message zod en anglais).
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { code: '' },
  });
  const { verifyBlocks, smsChallenges } = useServices();
  const current = useVerifyBlock(verifyBlocks, phone, path);
  const { block, remaining, active } = current;
  // Un blocage des codes SMS rend inutile d'en demander un autre, quel que soit l'écran.
  const smsBlocked = useVerifyBlock(verifyBlocks, phone, 'sms').active;
  const locked = active && !block?.teamCode;
  // Le 429 de la vérification a son propre affichage, celui du blocage.
  const verifyError =
    verify.error instanceof ApiError && verify.error.status === 429 ? null : verify.error;
  // Sans demande de SMS, le serveur contrôle le numéro pour la première fois à la vérification.
  const numberError = serverPhoneError(verify.error);
  const refused = verifyError instanceof ApiError && verifyError.code === 'invalid_otp';
  const error =
    form.formState.errors.code?.message ??
    (refused ? t(`auth.code.refused.${path}`) : undefined) ??
    (verifyError && !numberError ? verifyMessageFor(verifyError) : undefined) ??
    (request.error && !smsBlocked ? messageFor(request.error) : undefined);
  let status = '';
  if (!active && request.isSuccess && sms) status = t('auth.code.resent');
  else if (block && !active) status = t('auth.block.over');
  const { setFocus } = form;
  useEffect(() => {
    setFocus('code');
  }, [setFocus]);
  // Au blocage, le bouton touché se désactive et perd le focus : on revient au champ.
  useEffect(() => {
    if (locked) setFocus('code');
  }, [locked, setFocus]);

  const requestSms = () => {
    verify.reset();
    const typed = form.getValues('code');
    request.send(phone, () => {
      // Un code de l'équipe saisi pendant l'attente n'est pas effacé sous les doigts.
      if (!sms && form.getValues('code') === typed) onSwitch('sms');
    });
  };
  // Après un rechargement, rien ne dit que le SMS est parti pour le numéro ressaisi.
  let intro: 'sentTo' | 'resumed' | 'enterFor' = 'enterFor';
  if (sms) intro = smsChallenges.latest()?.phone ? 'sentTo' : 'resumed';

  const requestButton = (
    <>
      <Button
        variant="quiet"
        icon={sms ? RotateCw : MessageSquare}
        type="button"
        aria-describedby={
          [smsBlocked && active && 'verify-wait', wait.held && 'sms-wait']
            .filter(Boolean)
            .join(' ') || undefined
        }
        disabled={request.isPending || wait.held || verify.isPending || smsBlocked}
        onClick={requestSms}
      >
        {t(sms ? 'auth.code.resend' : 'auth.code.requestNew')}
      </Button>
      <SmsWaitNotice seconds={wait.seconds} busy={wait.busy && !request.isPending} />
    </>
  );

  return (
    <form
      className={styles.form}
      noValidate
      onSubmit={form.handleSubmit(({ code }) => {
        if (locked) return;
        if (!request.isPending) request.reset();
        verify.mutate({ phone, code, path });
      })}
    >
      <p id="code-intro" className={styles.muted}>
        {t(`auth.code.${intro}`, { phone: formatPhone(phone) })}
      </p>
      {numberError && (
        <p id="number-error" role="alert">
          {numberError} {t('auth.code.fixPhone')}
        </p>
      )}
      {/* En haut : loin de l'endroit touché à l'étape précédente (double toucher). */}
      <Button
        variant="quiet"
        icon={ArrowLeft}
        type="button"
        aria-describedby={numberError ? 'number-error' : undefined}
        // Une réponse qui arriverait après le retour au numéro ouvrirait quand même la session.
        disabled={verify.isPending}
        onClick={onChangePhone}
      >
        {t('auth.code.changePhone')}
      </Button>
      {/* Code de l'équipe : en haut aussi. Sous « Se connecter », un double toucher sur « J'ai un
          code de l'équipe » tombait sur la demande d'un SMS. */}
      {!sms && smsPending && (
        <Button
          variant="secondary"
          icon={MessageSquare}
          type="button"
          disabled={verify.isPending}
          onClick={() => onSwitch('sms')}
        >
          {t('auth.phone.resume')}
        </Button>
      )}
      {!sms && requestButton}
      <Controller
        control={form.control}
        name="code"
        render={({ field }) => (
          <OtpInput
            ref={field.ref}
            label={t(sms ? 'auth.code.label' : 'auth.code.teamLabel')}
            value={field.value}
            error={error}
            announce="alert"
            describedBy="code-intro"
            onChange={(value) => {
              field.onChange(value);
              if (!verify.isPending) verify.reset();
            }}
          />
        )}
      />
      {block && active && <VerifyBlockNotice block={block} remaining={remaining} path={path} />}
      <Button
        icon={LogIn}
        type="submit"
        aria-describedby={active ? 'verify-wait' : undefined}
        disabled={verify.isPending || locked}
      >
        {verify.isPending ? t('auth.code.submitting') : t('auth.code.submit')}
      </Button>
      {/* Un nouveau code de l'équipe lève le blocage avant la fin du délai. */}
      {!sms && locked && (
        <Button
          variant="secondary"
          icon={KeyRound}
          type="button"
          onClick={() => {
            verifyBlocks.allowTeamCode(phone);
            verify.reset();
            form.resetField('code');
            setFocus('code');
          }}
        >
          {t('auth.block.haveTeamCode')}
        </Button>
      )}
      {sms && requestButton}
      {sms && (
        <Button
          variant="quiet"
          icon={KeyRound}
          type="button"
          disabled={verify.isPending}
          onClick={() => onSwitch('team')}
        >
          {t('auth.phone.haveCode')}
        </Button>
      )}
      <p role="status">{status}</p>
    </form>
  );
}
