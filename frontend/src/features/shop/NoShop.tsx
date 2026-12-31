import { Plus, Store } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { PanelMessage } from '../../components/ui/PanelMessage';
import { useOnline } from '../../components/ui/useOnline';
import { useProfile } from '../profile/profileApi';
import { CannotCreate } from './CannotCreate';
import { PresentActivity } from './PresentActivity';
import { roleRefusal } from './refusal';

/** Pas de vitrine : l'invitation à la créer n'est faite qu'à qui le peut. */
export function NoShop({ titled }: { titled?: boolean }) {
  const { t } = useTranslation();
  const profile = useProfile();
  const online = useOnline();

  if (profile.isPending && online) {
    return <div role="status" aria-label={t('shop.loading')} className="skeleton" />;
  }
  // Profil illisible : le lien reste, l'écran de création contrôle à son tour.
  const role = profile.data?.role;
  const refusal = roleRefusal(role);
  if (refusal) {
    return <CannotCreate reason={refusal} title={titled ? t('profile.myShop') : undefined} />;
  }
  const client = role === 'client';
  const title = client ? t('shop.present.title') : t('shop.none.title');
  return (
    <PanelMessage icon={Store} title={titled ? title : undefined}>
      {client ? <PresentActivity /> : <p>{t('shop.none.text')}</p>}
      {client && <p>{t('shop.present.public')}</p>}
      <ButtonLink icon={Plus} to="/vitrine/nouvelle">
        {t('shop.none.create')}
      </ButtonLink>
    </PanelMessage>
  );
}
