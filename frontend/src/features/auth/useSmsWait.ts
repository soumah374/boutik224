import { useSyncExternalStore } from 'react';
import { useServices } from '../../app/ServicesContext';
import { useCountdownTick } from './useCountdownTick';

/** Ce qui retient un nouveau SMS pour ce numéro. */
export function useSmsWait(phone: string) {
  const { smsGuard } = useServices();
  useSyncExternalStore(smsGuard.subscribe, smsGuard.version);
  const seconds = Math.ceil(smsGuard.waitMs(phone) / 1000);
  const busy = smsGuard.busy(phone);
  useCountdownTick(seconds > 0);
  return { seconds, busy, held: busy || seconds > 0 };
}
