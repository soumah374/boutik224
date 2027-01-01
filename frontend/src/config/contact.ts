/**
 * Coordonnées de l'équipe, à remplir ici et nulle part ailleurs (FE-042). Une valeur laissée vide
 * masque son bouton sur `/aide`. Le format est contrôlé par `contact.test.ts` (`npm test`).
 *
 * - `whatsapp` : un mobile, « +224 » puis 9 chiffres commençant par 6, sans espace ;
 * - `phone` : « +224 » puis 9 chiffres commençant par 6 ou 3, sans espace ;
 * - `email` : l'adresse seule ;
 * - `hours` : une entrée par plage, `from` et `to` parmi mon, tue, wed, thu, fri, sat, sun
 *   (le même jour deux fois pour un seul jour), `open` et `close` au format « HH:MM »,
 *   heure de Conakry.
 */
export type ContactDay = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun';

export interface ContactHours {
  from: ContactDay;
  to: ContactDay;
  open: string;
  close: string;
}

export interface ContactConfig {
  whatsapp: string;
  phone: string;
  email: string;
  hours: ContactHours[];
}

export const CONTACT: ContactConfig = {
  whatsapp: '',
  phone: '',
  email: '',
  hours: [],
};
