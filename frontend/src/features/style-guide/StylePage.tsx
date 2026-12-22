import { Moon, Sun } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { DEMO_PHONE } from '../../demo/data';
import i18n from '../../i18n';
import fr from './fr.json';
import { ButtonSamples, FieldSamples } from './formSamples';
import { CardSamples, LoyaltySamples, TagSamples } from './cardSamples';
import { OverlaySamples, StateSamples, TableSamples } from './stateSamples';
import styles from './StylePage.module.css';
import { useForcedTheme } from './useForcedTheme';

// Textes du guide ajoutés avec la page : ils ne pèsent pas sur le chargement initial.
i18n.addResourceBundle('fr', 'translation', fr, true, true);

export default function StylePage() {
  const { t } = useTranslation();
  const [theme, setTheme] = useForcedTheme();
  const dark = theme === 'dark';
  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <h1>{t('styleGuide.title')}</h1>
        <Button
          variant="secondary"
          icon={dark ? Sun : Moon}
          onClick={() => setTheme(dark ? 'light' : 'dark')}
        >
          {dark ? t('styleGuide.light') : t('styleGuide.dark')}
        </Button>
      </header>
      <p className={styles.demo}>
        <strong>{t('styleGuide.demo')}</strong>
        <br />
        {t('styleGuide.demoNote', { phone: DEMO_PHONE })}
      </p>
      <ButtonSamples />
      <FieldSamples />
      <CardSamples />
      <TagSamples />
      <LoyaltySamples />
      <OverlaySamples />
      <StateSamples />
      <TableSamples />
    </main>
  );
}
