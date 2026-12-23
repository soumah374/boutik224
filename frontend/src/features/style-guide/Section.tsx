import { useContext, useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { PanelContext } from './panel';
import styles from './StylePage.module.css';

export function Section({ name, children }: { name: string; children: ReactNode }) {
  const { t } = useTranslation();
  const id = useId();
  const panel = useContext(PanelContext);
  return (
    <section className={styles.section} aria-labelledby={`${panel.id} ${id}`}>
      <h3 id={id}>{t(`styleGuide.sections.${name}`)}</h3>
      {children}
    </section>
  );
}
