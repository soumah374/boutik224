import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';

/**
 * Compte non professionnel : le serveur refuserait la création, et aucun endpoint ne permet de le
 * devenir. On le dit avant toute saisie, sans inventer de démarche.
 */
export function NotProfessional() {
  const { t } = useTranslation();
  return (
    <>
      <p>{t('shop.onlyPro.text')}</p>
      <p>{t('shop.onlyPro.later')}</p>
      <Link className="button" to="/">
        {t('soon.home')}
      </Link>
    </>
  );
}
