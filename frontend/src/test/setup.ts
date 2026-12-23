import '@testing-library/jest-dom/vitest';
import { expect } from 'vitest';
import * as axeMatchers from 'vitest-axe/matchers';

expect.extend(axeMatchers);

// Une mise à jour ou un module différé arrivés après la fin du test ne vérifient rien : le test
// attend l'état final, et l'avertissement de React le fait échouer.
const actWarnings: string[] = [];
const report = console.error.bind(console);
console.error = (...args: unknown[]) => {
  if (/not wrapped in act\(/.test(String(args[0]))) actWarnings.push(args.slice(0, 2).join(' '));
  report(...args);
};
afterEach(() => {
  expect(actWarnings.splice(0), 'avertissements act(...)').toEqual([]);
});

// Le stockage du navigateur (dernière copie des référentiels) ne passe pas d'un test à l'autre.
afterEach(() => globalThis.localStorage?.clear());

// jsdom n'implémente pas canvas ; axe-core le sonde et journalise une erreur sans conséquence.
if (typeof HTMLCanvasElement !== 'undefined') {
  HTMLCanvasElement.prototype.getContext = (() =>
    null) as typeof HTMLCanvasElement.prototype.getContext;
}

// jsdom n'implémente pas Blob.stream(), dont MSW a besoin sous Node 22 pour lire un FormData
// contenant un fichier (sans lui, la requête simulée ne se termine jamais).
if (typeof Blob !== 'undefined' && typeof Blob.prototype.stream !== 'function') {
  Blob.prototype.stream = function stream(this: Blob) {
    return new ReadableStream<Uint8Array<ArrayBuffer>>({
      start: (controller) => {
        const reader = new FileReader();
        reader.onload = () => {
          controller.enqueue(new Uint8Array(reader.result as ArrayBuffer));
          controller.close();
        };
        reader.onerror = () => controller.error(reader.error);
        reader.readAsArrayBuffer(this);
      },
    });
  };
}
