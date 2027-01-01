import { useEffect, type RefObject } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';

/**
 * Lien direct : la question de l'ancre s'ouvre, ou le titre du sujet reçoit le focus. Sans ancre,
 * une page ouverte par un lien commence en haut, focus sur son titre ; au retour, rien ne bouge.
 */
export function useAnchor(page: RefObject<HTMLElement>) {
  const { key, hash } = useLocation();
  const back = useNavigationType() === 'POP';

  useEffect(() => {
    const root = page.current;
    if (!root) return;
    const id = hash.slice(1);
    if (!id) {
      if (back) return;
      document.documentElement.scrollTop = 0;
      root.querySelector('h1')?.focus({ preventScroll: true });
      return;
    }
    const target = document.getElementById(id);
    // Le lien d'évitement (`#contenu`) vise hors de la page : la coquille s'en charge.
    if (!target || !root.contains(target)) return;
    if (target instanceof HTMLDetailsElement) target.open = true;
    target.querySelector<HTMLElement>('summary, h2')?.focus({ preventScroll: true });
    target.scrollIntoView?.({ block: 'start' });
  }, [page, key, hash, back]);
}
