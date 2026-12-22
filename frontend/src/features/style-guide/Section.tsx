import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import styles from './StylePage.module.css';

export function Section({
  name,
  children,
  demo,
}: {
  name: string;
  children: ReactNode;
  /** La section contient des données fictives. */
  demo?: boolean;
}) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <section className={styles.section} aria-labelledby={id}>
      <h2 id={id}>{t(`styleGuide.sections.${name}`)}</h2>
      {demo && <p className={styles.tag}>{t('styleGuide.demo')}</p>}
      {children}
    </section>
  );
}
