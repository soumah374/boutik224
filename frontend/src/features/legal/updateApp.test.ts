import { updateApp } from './updateApp';

function worker() {
  const listeners: (() => void)[] = [];
  return {
    state: 'installing',
    addEventListener: (_: string, listener: () => void) => listeners.push(listener),
    activate() {
      this.state = 'activated';
      listeners.forEach((listener) => listener());
    },
  };
}
const container = (registration: unknown) =>
  ({ getRegistration: () => Promise.resolve(registration) }) as unknown as ServiceWorkerContainer;

describe('mise à jour de l’application', () => {
  it('sans service worker : recharge la page', async () => {
    const reload = vi.fn();
    await updateApp({ serviceWorker: undefined, reload });
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it('attend la nouvelle version avant de recharger', async () => {
    const reload = vi.fn();
    const next = worker();
    const serviceWorker = container({ update: () => Promise.resolve(), installing: next });
    const done = updateApp({ serviceWorker, reload });
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(reload).not.toHaveBeenCalled();
    next.activate();
    await done;
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it.each([
    ['la recherche échoue', { update: () => Promise.reject(new Error('réseau')) }],
    ['la recherche ne répond pas', { update: () => new Promise(() => undefined) }],
    ['la version ne s’installe jamais', { update: () => Promise.resolve(), installing: worker() }],
  ])('%s : recharge quand même', async (_, registration) => {
    const reload = vi.fn();
    await updateApp({ serviceWorker: container(registration), reload, timeoutMs: 20 });
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
