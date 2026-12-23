/** Signale que les cartes sont fictives. Jamais livré en production. */
import { Info } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import i18n from '../i18n';
import styles from './CardsDemo.module.css';
import texts from './cards.json';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

export default function CardsDemo() {
  const { t } = useTranslation();
  return (
    <p className={styles.marker}>
      <Info size={22} />
      <strong>{t('demoCards.marker')}</strong>
    </p>
  );
}
