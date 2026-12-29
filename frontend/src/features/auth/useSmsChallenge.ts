import { useSyncExternalStore } from 'react';
import { useServices } from '../../app/ServicesContext';
import { samePhone } from './phoneKey';

/**
 * Vrai si un code SMS demandé ici peut encore être saisi pour ce numéro. Sans numéro connu (page
 * rechargée) ou sans saisie, on le propose : le serveur reste seul juge.
 */
export function useSmsPending(phone: string): boolean {
  const { smsChallenges } = useServices();
  const pending = useSyncExternalStore(smsChallenges.subscribe, smsChallenges.pending);
  if (!pending) return false;
  return !pending.phone || phone === '' || samePhone(pending.phone, phone);
}
