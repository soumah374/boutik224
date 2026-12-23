import { createContext, useContext, useLayoutEffect } from 'react';

/** Déclare un motif affiché par l'écran ; renvoie de quoi le retirer. */
export const MotifSlotContext = createContext<(() => () => void) | null>(null);

/**
 * Un seul emplacement de motif par écran (§2) : la bande de l'en-tête s'efface dès qu'un autre
 * motif est affiché. Hors de la coquille (tests, guide de style), rien ne se passe.
 */
export function useClaimMotif(claims: boolean) {
  const claim = useContext(MotifSlotContext);
  useLayoutEffect(() => (claims && claim ? claim() : undefined), [claim, claims]);
}
