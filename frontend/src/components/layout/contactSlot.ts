import { createContext } from 'react';

/**
 * Emplacement au-dessus de la navigation basse, pour les actions qui doivent rester à l'écran.
 * `undefined` : pas de coquille ; `null` : coquille pas encore montée.
 */
export const ContactSlotContext = createContext<HTMLElement | null | undefined>(undefined);
