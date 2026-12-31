import { useTranslation } from 'react-i18next';

/** Ce que devenir professionnel change, dit avant toute création. */
export function PresentActivity() {
  const { t } = useTranslation();
  return (
    <>
      <p>{t('shop.present.page')}</p>
      <p>{t('shop.present.later')}</p>
      <p>
        <strong>{t('shop.present.pro')}</strong>
      </p>
    </>
  );
}
