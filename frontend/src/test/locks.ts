/**
 * Web Locks, absent de Node et de jsdom : assez pour le client (`request` avec signal, un seul
 * détenteur par nom, file d'attente). Les navigateurs visés le fournissent.
 */
export function createLocks(): LockManager {
  const tails = new Map<string, Promise<unknown>>();
  const request = (name: string, options: LockOptions, task: () => unknown) => {
    const previous = tails.get(name) ?? Promise.resolve();
    let abandoned = false;
    const granted = new Promise<void>((resolve, reject) => {
      options.signal?.addEventListener('abort', () => {
        abandoned = true;
        reject(new DOMException('aborted', 'AbortError'));
      });
      void previous.then(() => resolve());
    });
    const run = granted.then(() => (abandoned ? undefined : task()));
    tails.set(
      name,
      Promise.allSettled([previous, run]).then(() => undefined),
    );
    return run;
  };
  return { request } as unknown as LockManager;
}
