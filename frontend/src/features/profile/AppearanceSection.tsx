import { useTranslation } from 'react-i18next';
import { useTheme, type ThemeChoice } from '../../theme/theme';
import styles from './Profile.module.css';

const CHOICES: ThemeChoice[] = ['auto', 'light', 'dark'];

/** Réglage de l'appareil, pas du compte : il reste disponible sans réseau. */
export function AppearanceSection() {
  const { t } = useTranslation();
  const { choice, choose } = useTheme();

  return (
    <section className={styles.card} aria-labelledby="appearance-title">
      <h2 id="appearance-title">{t('theme.title')}</h2>
      <div role="group" aria-labelledby="appearance-title">
        {CHOICES.map((value) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name="theme"
              value={value}
              checked={choice === value}
              onChange={() => choose(value)}
            />
            {t(`theme.choices.${value}`)}
          </label>
        ))}
      </div>
    </section>
  );
}
