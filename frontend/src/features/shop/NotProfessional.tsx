import { House, Store } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { PanelMessage } from '../../components/ui/PanelMessage';

/**
 * Compte non professionnel : le serveur refuserait la création, et aucun endpoint ne permet de le
 * devenir. On le dit avant toute saisie, sans inventer de démarche.
 */
export function NotProfessional({ title }: { title?: string | undefined }) {
  const { t } = useTranslation();
  return (
    <PanelMessage icon={Store} title={title}>
      <p>{t('shop.onlyPro.text')}</p>
      <p>{t('shop.onlyPro.later')}</p>
      <ButtonLink icon={House} to="/">
        {t('soon.home')}
      </ButtonLink>
    </PanelMessage>
  );
}
