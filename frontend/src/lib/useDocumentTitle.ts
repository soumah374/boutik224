import { useEffect } from 'react';
import { BRAND_NAME } from '../config/brand';

/** Nomme l'onglet d'après l'écran, et rend le titre en le quittant. */
export function useDocumentTitle(title: string) {
  useEffect(() => {
    document.title = `${title} – ${BRAND_NAME}`;
    return () => {
      document.title = BRAND_NAME;
    };
  }, [title]);
}
