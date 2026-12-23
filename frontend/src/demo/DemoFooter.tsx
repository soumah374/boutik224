/** Pied de page des versions d'essai. Jamais livré en production. */
import { useTranslation } from 'react-i18next';
import i18n from '../i18n';
import texts from './shell.json';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

export default function DemoFooter() {
  const { t } = useTranslation();
  return <>{t('demoShell.footer')}</>;
}
