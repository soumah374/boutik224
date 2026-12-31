import { House, ShieldAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { PanelMessage } from '../../components/ui/PanelMessage';

/** `reserved` : le rôle du compte ; `denied` : le serveur a répondu 403. */
export function AdminRefused({ reason }: { reason: 'reserved' | 'denied' }) {
  const { t } = useTranslation();
  return (
    <PanelMessage icon={ShieldAlert} title={t(`admin.${reason}Title`)}>
      <p>{t(`admin.${reason}Text`)}</p>
      <ButtonLink icon={House} to="/">
        {t('soon.home')}
      </ButtonLink>
    </PanelMessage>
  );
}
