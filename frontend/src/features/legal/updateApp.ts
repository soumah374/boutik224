/** Installe la version la plus récente de l'application, puis recharge la page. */
interface Browser {
  serviceWorker: ServiceWorkerContainer | undefined;
  reload: () => void;
  /** Réseau lent : on recharge de toute façon passé ce délai. */
  timeoutMs?: number;
}

const browser = (): Browser => ({
  serviceWorker: navigator.serviceWorker,
  reload: () => window.location.reload(),
});

async function install(container: ServiceWorkerContainer | undefined) {
  const registration = await container?.getRegistration();
  if (!registration) return;
  await registration.update();
  const next = registration.installing ?? registration.waiting;
  if (!next) return;
  await new Promise<void>((resolve) => {
    const settled = () => {
      if (next.state === 'activated' || next.state === 'redundant') resolve();
    };
    next.addEventListener('statechange', settled);
    settled();
  });
}

export async function updateApp({ serviceWorker, reload, timeoutMs = 10_000 } = browser()) {
  await Promise.race([
    install(serviceWorker).catch(() => undefined),
    new Promise((resolve) => setTimeout(resolve, timeoutMs)),
  ]);
  reload();
}
