import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { waitText } from '../../api/errors';

/**
 * Temps restant avant un nouveau SMS : écrit à l'écran, hors zone vivante ; le lecteur d'écran n'est
 * prévenu qu'au début et à la fin.
 */
export function SmsWaitNotice({ seconds, busy }: { seconds: number; busy: boolean }) {
  const { t } = useTranslation();
  const waiting = seconds > 0;
  let text = '';
  if (waiting) text = t('auth.sms.wait', { wait: waitText(seconds) });
  if (busy) text = t('auth.sms.pending');
  const [announced, setAnnounced] = useState('');
  const was = useRef(false);
  useEffect(() => {
    if (waiting && !was.current) setAnnounced(t('auth.sms.wait', { wait: waitText(seconds) }));
    else if (!waiting && was.current) setAnnounced(t('auth.sms.ready'));
    was.current = waiting;
    // Le texte est figé au début : le temps qui passe n'est pas relu.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting, t]);

  return (
    <>
      <p id="sms-wait" data-testid="sms-wait">
        {text}
      </p>
      <div className="sr-only" aria-live="polite" data-testid="sms-announce">
        {announced}
      </div>
    </>
  );
}
