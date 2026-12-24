/** Thème clair ou sombre : celui du système, sauf choix fait sur cet appareil. */
import { useEffect, useSyncExternalStore } from 'react';
import { useMediaQuery } from '../components/ui/useMediaQuery';

export type Theme = 'light' | 'dark';
/** `auto` : le réglage du téléphone, rien de mémorisé. */
export type ThemeChoice = Theme | 'auto';

/** Même clé que `public/theme.js`. */
const KEY = 'boutik224.theme';

const forced = (): Theme | null => {
  const value = document.documentElement.getAttribute('data-theme');
  return value === 'light' || value === 'dark' ? value : null;
};

/** Choix fait dans un autre onglet (`key` nulle : stockage vidé). */
function follow({ key, newValue }: StorageEvent) {
  if (key !== null && key !== KEY) return;
  const root = document.documentElement;
  if (newValue === 'light' || newValue === 'dark') root.setAttribute('data-theme', newValue);
  else if (newValue === null) {
    root.removeAttribute('data-theme');
    restoreBrowserBar();
  }
}

const subscribe = (notify: () => void) => {
  const observer = new MutationObserver(notify);
  observer.observe(document.documentElement, { attributeFilter: ['data-theme'] });
  // Une fonction par abonnement : le navigateur n'enregistre qu'une fois la même, et le départ d'un
  // abonné couperait l'écoute des autres.
  const listener = (event: StorageEvent) => follow(event);
  window.addEventListener('storage', listener);
  return () => {
    observer.disconnect();
    window.removeEventListener('storage', listener);
  };
};

/** Couleurs d'origine de la barre, celles que le navigateur choisit selon le système. */
const initialBar = new WeakMap<HTMLMetaElement, string>();
const barMetas = () => document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]');

function restoreBrowserBar() {
  barMetas().forEach((meta) => (meta.content = initialBar.get(meta) ?? meta.content));
}

/** La barre du navigateur suit la page, pas seulement le réglage du téléphone. */
function paintBrowserBar() {
  const background = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  if (!background) return;
  barMetas().forEach((meta) => {
    if (!initialBar.has(meta)) initialBar.set(meta, meta.content);
    meta.content = background;
  });
}

export function useTheme() {
  const forcedTheme = useSyncExternalStore(subscribe, forced);
  const system: Theme = useMediaQuery('(prefers-color-scheme: dark)') ? 'dark' : 'light';
  const theme = forcedTheme ?? system;

  useEffect(() => {
    if (forcedTheme) paintBrowserBar();
  }, [forcedTheme]);

  const choose = (next: ThemeChoice) => {
    const root = document.documentElement;
    // Un seul attribut sur la racine : toute la page change d'un coup.
    if (next === 'auto') {
      root.removeAttribute('data-theme');
      restoreBrowserBar();
    } else root.setAttribute('data-theme', next);
    try {
      if (next === 'auto') localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, next);
    } catch {
      // Stockage refusé : le choix vaut pour cette visite.
    }
  };
  return {
    theme,
    choice: (forcedTheme ?? 'auto') as ThemeChoice,
    choose,
    toggle: () => choose(theme === 'dark' ? 'light' : 'dark'),
  };
}
