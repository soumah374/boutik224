import { CircleHelp, House, Store, UserRound } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { PanelMessage } from '../../components/ui/PanelMessage';
import type { Refusal } from './refusal';

/**
 * Compte qui ne peut pas créer de vitrine. `answered` : refus reçu après l'envoi, annoncé et
 * porteur du focus, le formulaire qui l'avait ayant disparu.
 */
export function CannotCreate({
  reason,
  title,
  answered = false,
}: {
  reason: Refusal;
  title?: string | undefined;
  answered?: boolean;
}) {
  const { t } = useTranslation();
  const message = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (answered) message.current?.focus();
  }, [answered]);
  return (
    <PanelMessage icon={Store} title={title}>
      <p ref={message} tabIndex={-1} {...(answered && { role: 'alert' })}>
        {t(`shop.refused.${reason}`)}
      </p>
      {/* Les refus qui renvoient à l'équipe mènent à ses contacts. */}
      {reason !== 'team' && (
        <ButtonLink icon={CircleHelp} to="/aide#contact">
          {t('help.link')}
        </ButtonLink>
      )}
      <ButtonLink icon={House} variant={reason === 'team' ? 'primary' : 'secondary'} to="/">
        {t('soon.home')}
      </ButtonLink>
      <ButtonLink variant="secondary" icon={UserRound} to="/profil">
        {t('shop.refused.profile')}
      </ButtonLink>
    </PanelMessage>
  );
}
