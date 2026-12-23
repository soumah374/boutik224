/** Ce que l'API ne fournit pas encore sur la vitrine. Jamais livré en production. */
import { Info, Scissors } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Badge } from '../components/ui/Badge';
import { Photo } from '../components/ui/Photo';
import { Rating } from '../components/ui/Rating';
import { Review } from '../components/ui/Review';
import i18n from '../i18n';
import { demoReview } from './data';
import texts from './shop.json';
import styles from './ShopDemo.module.css';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

export default function ShopDemo() {
  const { t } = useTranslation();
  return (
    <section className={styles.demo}>
      <p className={styles.marker}>
        <Info size={22} />
        <strong>{t('demoShop.marker')}</strong>
        <span>{t('demoShop.explain')}</span>
      </p>
      <div className={styles.badges}>
        <Badge kind="phone" />
        <Badge kind="field" />
        <Rating value={4.5} count={12} />
      </div>
      <h2>{t('demoShop.work')}</h2>
      <ul className={styles.work}>
        {['demoShop.workOne', 'demoShop.workTwo'].map((key) => (
          <li key={key}>
            <Photo sizes="50vw" placeholderIcon={<Scissors />} />
            <p>{t(key)}</p>
          </li>
        ))}
      </ul>
      <h2>{t('demoShop.reviews')}</h2>
      <Review {...demoReview} />
    </section>
  );
}
