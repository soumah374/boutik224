import { useTranslation } from 'react-i18next';
import styles from './Login.module.css';

const STEPS = ['phone', 'code'] as const;

/** Où en est la personne : la maquette numérote les étapes au-dessus de la carte. */
export function LoginSteps({ current }: { current: (typeof STEPS)[number] }) {
  const { t } = useTranslation();
  return (
    <ol className={styles.steps} aria-label={t('auth.steps.label')}>
      {STEPS.map((step, index) => (
        <li key={step} aria-current={step === current ? 'step' : undefined}>
          <span className={styles.number}>{index + 1}</span>
          {t(`auth.steps.${step}`)}
        </li>
      ))}
    </ol>
  );
}
