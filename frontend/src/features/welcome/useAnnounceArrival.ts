import { useEffect } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';

/** État d'un lien de l'accueil des nouveaux venus : la page d'arrivée s'annonce. */
export const FROM_WELCOME = { fromWelcome: true };

/**
 * L'accueil des nouveaux venus vient d'être fermé : la page suivante s'ouvre en haut, le focus sur
 * son titre, même s'il arrive après son code. Pas au retour arrière, où la personne retrouve sa place.
 */
export function useAnnounceArrival(content: string) {
  const { key, state } = useLocation();
  const back = useNavigationType() === 'POP';
  const arrived = Boolean((state as { fromWelcome?: boolean } | null)?.fromWelcome) && !back;

  useEffect(() => {
    const root = document.getElementById(content);
    if (!arrived || !root) return;
    const announce = () => {
      const title = root.querySelector('h1');
      if (!title) return false;
      document.documentElement.scrollTop = 0;
      title.tabIndex = -1;
      title.dataset.announced = '';
      title.focus({ preventScroll: true });
      return true;
    };
    if (announce()) return;
    const waiting = new MutationObserver(() => {
      if (announce()) waiting.disconnect();
    });
    waiting.observe(root, { childList: true, subtree: true });
    return () => waiting.disconnect();
  }, [content, key, arrived]);
}
