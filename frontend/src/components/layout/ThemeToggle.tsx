import { Moon, Sun } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../../theme/theme';
import { Button } from '../ui/Button';
import styles from './AppShell.module.css';

/** Le bouton nomme le thème qu'il donnera. */
export function ThemeToggle() {
  const { t } = useTranslation();
  const { theme, toggle } = useTheme();
  const dark = theme === 'dark';
  return (
    <Button variant="quiet" icon={dark ? Sun : Moon} className={styles.tool} onClick={toggle}>
      {t(dark ? 'theme.light' : 'theme.dark')}
    </Button>
  );
}
