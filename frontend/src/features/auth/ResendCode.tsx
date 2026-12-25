import { MessageSquare, RotateCw } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import styles from './Login.module.css';

interface ResendCodeProps {
  label: string;
  needsConfirmation: boolean;
  disabled: boolean;
  onResend: () => void;
  /** La personne garde son code : la confirmation se referme. */
  onKeep: () => void;
}

/**
 * Renvoi d'un code. Avec confirmation, il faut ouvrir, cocher puis envoyer : trois gestes à des
 * endroits différents, qu'un double ou triple toucher ne peut pas enchaîner.
 */
export function ResendCode({
  label,
  needsConfirmation,
  disabled,
  onResend,
  onKeep,
}: ResendCodeProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const cancelled = useRef(false);

  useEffect(() => {
    if (open) panel.current?.focus();
    else if (cancelled.current) trigger.current?.focus();
    cancelled.current = false;
  }, [open]);

  const close = () => {
    setOpen(false);
    setAccepted(false);
  };

  return (
    <>
      <p id="resend-warning" className={styles.muted}>
        {t('auth.code.resendWarning')}
      </p>
      {open ? (
        <div
          ref={panel}
          className={styles.confirm}
          tabIndex={-1}
          role="group"
          aria-labelledby="resend-title"
          aria-describedby="resend-warning"
        >
          <p id="resend-title">{t('auth.code.confirm.title')}</p>
          <label className="switch">
            <input
              type="checkbox"
              checked={accepted}
              onChange={(event) => setAccepted(event.target.checked)}
            />
            {t('auth.code.confirm.accept')}
          </label>
          <Button
            variant="secondary"
            icon={MessageSquare}
            type="button"
            disabled={!accepted || disabled}
            onClick={() => {
              close();
              onResend();
            }}
          >
            {t('auth.code.confirm.send')}
          </Button>
          <Button
            variant="quiet"
            type="button"
            onClick={() => {
              cancelled.current = true;
              close();
              onKeep();
            }}
          >
            {t('auth.code.confirm.keep')}
          </Button>
        </div>
      ) : (
        <Button
          ref={trigger}
          variant="quiet"
          icon={RotateCw}
          type="button"
          aria-describedby="resend-warning"
          disabled={disabled}
          onClick={needsConfirmation ? () => setOpen(true) : onResend}
        >
          {label}
        </Button>
      )}
    </>
  );
}
