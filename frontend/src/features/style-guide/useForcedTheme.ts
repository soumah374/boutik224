import { useEffect, useState } from 'react';

export type Theme = 'light' | 'dark';

const systemTheme = (): Theme =>
  window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';

/** Force le thème tant que la page est affichée, puis rend la main au réglage du téléphone. */
export function useForcedTheme() {
  const [theme, setTheme] = useState<Theme>(systemTheme);
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-theme', theme);
    // La barre du navigateur suit le thème forcé, pas seulement celui du téléphone.
    const background = getComputedStyle(root).getPropertyValue('--bg').trim();
    const metas = [...document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')];
    const before = metas.map((meta) => meta.content);
    if (background) metas.forEach((meta) => (meta.content = background));
    return () => {
      root.removeAttribute('data-theme');
      metas.forEach((meta, i) => (meta.content = before[i]!));
    };
  }, [theme]);
  return [theme, setTheme] as const;
}
