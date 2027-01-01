import { useQueryClient, type QueryClient } from '@tanstack/react-query';
import { useEffect, useLayoutEffect, useState } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';

/** Où en était l'accueil quand on l'a quitté. En mémoire seulement : rien sur le téléphone. */
interface Place {
  key: string;
  pages: number;
  scroll: number;
}

const places = new WeakMap<QueryClient, Place>();

/**
 * Au retour, les annonces chargées et la hauteur de défilement. Le navigateur essaie avant que la
 * page soit dessinée, donc trop tôt pour la retrouver seul.
 */
export function useReturnToPlace() {
  const client = useQueryClient();
  const { key } = useLocation();
  const returning = useNavigationType() === 'POP';
  const [left] = useState(() => {
    const place = places.get(client);
    return returning && place?.key === key ? place : undefined;
  });
  const [pages, setPages] = useState(left?.pages ?? 1);

  useLayoutEffect(() => {
    if (!left) return;
    const restore = () => window.scrollTo(0, left.scroll);
    restore();
    // La bande de motif de l'en-tête revient juste après : le navigateur décalerait de sa hauteur.
    const frame = requestAnimationFrame(restore);
    return () => cancelAnimationFrame(frame);
  }, [left]);

  // Retiré avant le dessin de la page suivante, qui remonterait sinon la hauteur retenue.
  useLayoutEffect(() => {
    const keep = () => places.set(client, { key, pages, scroll: window.scrollY });
    window.addEventListener('scroll', keep, { passive: true });
    return () => window.removeEventListener('scroll', keep);
  }, [client, key, pages]);

  // La position est aussi retenue sans défilement (dernière page chargée, puis un appui).
  useEffect(() => {
    places.set(client, { key, pages, scroll: window.scrollY });
  }, [client, key, pages]);

  return [pages, setPages] as const;
}
