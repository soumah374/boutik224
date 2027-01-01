/**
 * « Continuer pour le moment » : quand un texte demandé ne peut pas être montré, personne ne reste
 * bloqué. Rien n'est accepté ; tenu en mémoire seulement, pour ce compte et ces textes.
 */
import type { Profile } from '../profile/profileApi';

export interface Postponed {
  key?: string;
}

export const postponeKey = (profile: Profile) =>
  [profile.id, ...(profile.legal?.pending ?? []).map((p) => `${p.document} ${p.version}`)].join();
