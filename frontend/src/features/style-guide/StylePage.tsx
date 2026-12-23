import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { BRAND_NAME } from '../../config/brand';
import i18n from '../../i18n';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { CardSamples, LoyaltySamples, TagSamples } from './cardSamples';
import fr from './fr.json';
import { ButtonSamples, FieldSamples } from './formSamples';
import { PanelContext } from './panel';
import { OverlaySamples, StateSamples, TableSamples } from './stateSamples';
import styles from './StylePage.module.css';

// Textes du guide ajoutés avec la page : ils ne pèsent pas sur le chargement initial.
i18n.addResourceBundle('fr', 'translation', fr, true, true);

/** Une colonne : tous les composants dans un mode de couleur, quel que soit celui de la page. */
function Panel({ theme }: { theme: 'light' | 'dark' }) {
  const { t } = useTranslation();
  const id = useId();
  const name = t(`styleGuide.panels.${theme}`);
  return (
    <PanelContext.Provider value={{ id, name }}>
      <section className={styles.panel} data-theme={theme} aria-labelledby={id}>
        <h2 id={id}>{name}</h2>
        <ButtonSamples />
        <FieldSamples />
        <TagSamples />
        <CardSamples />
        <LoyaltySamples />
        <OverlaySamples />
        <StateSamples />
        <TableSamples />
      </section>
    </PanelContext.Provider>
  );
}

export default function StylePage() {
  const { t } = useTranslation();
  const title = t('styleGuide.title', { brand: BRAND_NAME });
  useDocumentTitle(title);
  return (
    <main className={styles.page}>
      <h1>{title}</h1>
      <p className={styles.lead}>{t('styleGuide.lead')}</p>
      <div className={styles.panels}>
        <Panel theme="light" />
        <Panel theme="dark" />
      </div>
    </main>
  );
}
