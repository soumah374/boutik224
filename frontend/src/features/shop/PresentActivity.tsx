import { useTranslation } from 'react-i18next';

/** Ce que devenir professionnel change, dit avant toute création. */
export function PresentActivity() {
  const { t } = useTranslation();
  return (
    <>
      <p>{t('shop.present.page')}</p>
      <p>{t('shop.present.hidden')}</p>
      <p>{t('shop.present.later')}</p>
      <p>
        <strong>{t('shop.present.pro')}</strong>
      </p>
    </>
  );
}

/** Tout ce que la vitrine en ligne montrera (`ShopSerializer` et réalisations). */
export function PublicInfo() {
  const { t } = useTranslation();
  return (
    <>
      <p>{t('shop.present.public')}</p>
      <p>{t('shop.present.home')}</p>
      <p>{t('shop.present.account')}</p>
    </>
  );
}

/** « Ma vitrine » sans vitrine : le détail et l'accord sont sur l'écran de création. */
export function PresentOverview() {
  const { t } = useTranslation();
  return (
    <>
      {['page', 'hidden', 'later', 'pro'].map((key) => (
        <p key={key}>{t(`shop.present.overview.${key}`)}</p>
      ))}
    </>
  );
}
