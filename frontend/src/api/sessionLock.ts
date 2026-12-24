/**
 * Un seul renouvellement à la fois entre les onglets d'une même session (Web Locks). Sans ce verrou
 * (navigateur ancien, page non sécurisée), la tâche s'exécute quand même, mais sans droit au renvoi.
 */
import { ApiError, CLIENT_ERROR_CODES } from './errors';

export async function withSessionLock<T>(
  name: string,
  waitMs: number,
  task: (exclusive: boolean) => Promise<T>,
): Promise<T> {
  const locks = globalThis.navigator?.locks;
  if (!locks) return task(false);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), waitMs);
  let granted = false;
  try {
    return await locks.request(name, { signal: controller.signal }, () => {
      granted = true;
      clearTimeout(timer);
      return task(true);
    });
  } catch (error) {
    if (granted) throw error;
    // Un autre onglet tient le verrou trop longtemps : rien ne part, la session reste.
    if (controller.signal.aborted) {
      throw new ApiError({
        status: 0,
        code: CLIENT_ERROR_CODES.timeout,
        message: 'Délai dépassé.',
      });
    }
    return task(false);
  } finally {
    clearTimeout(timer);
  }
}
