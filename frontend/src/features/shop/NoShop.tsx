import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { useOnline } from '../../components/ui/useOnline';
import { useProfile } from '../profile/profileApi';
import { NotProfessional } from './NotProfessional';

/** Pas de vitrine : l'invitation à la créer n'est faite qu'à qui le peut. */
export function NoShop({ titled }: { titled?: boolean }) {
  const { t } = useTranslation();
  const profile = useProfile();
  const online = useOnline();

  if (profile.isPending && online) {
    return <div role="status" aria-label={t('shop.loading')} className="skeleton" />;
  }
  // Profil illisible : le lien reste, l'écran de création contrôle à son tour.
  const refused = profile.data !== undefined && profile.data.role !== 'pro';
  return (
    <>
      {titled && <h1>{t(refused ? 'profile.myShop' : 'shop.none.title')}</h1>}
      {refused ? (
        <NotProfessional />
      ) : (
        <>
          <p>{t('shop.none.text')}</p>
          <Link className="button" to="/vitrine/nouvelle">
            {t('shop.none.create')}
          </Link>
        </>
      )}
    </>
  );
}
