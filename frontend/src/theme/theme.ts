/** Thème clair ou sombre : celui du système, sauf choix fait sur cet appareil. */
import { useEffect, useSyncExternalStore } from 'react';
import { useMediaQuery } from '../components/ui/useMediaQuery';

export type Theme = 'light' | 'dark';

/** Même clé que `public/theme.js`. */
const KEY = 'boutik224.theme';

const forced = (): Theme | null => {
  const value = document.documentElement.getAttribute('data-theme');
  return value === 'light' || value === 'dark' ? value : null;
};

const subscribe = (notify: () => void) => {
  const observer = new MutationObserver(notify);
  observer.observe(document.documentElement, { attributeFilter: ['data-theme'] });
  return () => observer.disconnect();
};

/** La barre du navigateur suit la page, pas seulement le réglage du téléphone. */
function paintBrowserBar() {
  const background = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  if (!background) return;
  document
    .querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')
    .forEach((meta) => (meta.content = background));
}

export function useTheme() {
  const choice = useSyncExternalStore(subscribe, forced);
  const system: Theme = useMediaQuery('(prefers-color-scheme: dark)') ? 'dark' : 'light';
  const theme = choice ?? system;

  useEffect(() => {
    if (choice) paintBrowserBar();
  }, [choice]);

  const choose = (next: Theme) => {
    // Un seul attribut sur la racine : toute la page change d'un coup.
    document.documentElement.setAttribute('data-theme', next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // Stockage refusé : le choix vaut pour cette visite.
    }
  };
  return { theme, toggle: () => choose(theme === 'dark' ? 'light' : 'dark') };
}
