import { useSyncExternalStore } from 'react';
import { useServices } from '../../app/ServicesContext';

export function useSession() {
  const { tokens, sessionExpired } = useServices();
  const isAuthenticated = useSyncExternalStore(tokens.subscribe, tokens.hasSession);
  const expired = useSyncExternalStore(sessionExpired.subscribe, sessionExpired.get);
  return { isAuthenticated, sessionExpired: expired };
}
