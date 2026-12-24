import { CreditCard, Gift, Stamp, Store } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { EmptyState } from '../../components/ui/EmptyState';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { HomeLink } from './CardList';
import styles from './Cards.module.css';

const STEPS = [
  ['loyalty.stepVisit', Store],
  ['loyalty.stepStamp', Stamp],
  ['loyalty.stepReward', Gift],
] as const;

/** Production : pas encore de fidélité. On dit à quoi elle servira, sans montrer de fausse carte. */
export function ComingCards() {
  const { t } = useTranslation();
  useDocumentTitle(t('loyalty.soonDocument'));
  return (
    <main className={styles.page}>
      <div className={styles.detail}>
        <EmptyState
          icon={CreditCard}
          headingLevel={1}
          title={t('loyalty.soonTitle')}
          text={t('soon.label')}
        />
        <section>
          <h2 id="cards-use" className={styles.subheading}>
            {t('loyalty.use')}
          </h2>
          <ol className={styles.steps} aria-labelledby="cards-use">
            {STEPS.map(([key, Icon]) => (
              <li key={key}>
                <span className={styles.disc} aria-hidden="true">
                  <Icon size={28} />
                </span>
                <span>{t(key)}</span>
              </li>
            ))}
          </ol>
          <p>{t('loyalty.soonOffline')}</p>
          <HomeLink />
        </section>
      </div>
    </main>
  );
}
