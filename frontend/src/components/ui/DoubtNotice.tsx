import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import type { Doubt } from '../../lib/useDoubt';
import panels from './Panels.module.css';
import { RetryButton } from './RetryButton';

/** Dit qu'on ne sait pas, et propose de relire. */
export function DoubtNotice({ doubt, takeFocus }: { doubt: Doubt; takeFocus?: boolean }) {
  const { t } = useTranslation();
  const text = useRef<HTMLParagraphElement>(null);
  // Le bouton qui a lancé la demande disparaît : le focus vient sur l'explication.
  useEffect(() => {
    if (takeFocus) text.current?.focus();
  }, [takeFocus]);
  return (
    <div className={panels.column}>
      <p ref={text} role="alert" tabIndex={-1}>
        {t(`doubt.${doubt.about}`)}
      </p>
      {doubt.error !== null && <p role="alert">{messageFor(doubt.error)}</p>}
      <RetryButton error={doubt.error} onRetry={doubt.check} label={t('doubt.check')} />
    </div>
  );
}
