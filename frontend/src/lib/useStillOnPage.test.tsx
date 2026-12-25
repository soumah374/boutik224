/**
 * `useStillOnPage` lit une API interne de React Router : ces tests échouent si une mise à jour la
 * change, ou si l'application change de routeur.
 */
import { render } from '@testing-library/react';
import { BrowserRouter, createMemoryRouter, RouterProvider, useRouteError } from 'react-router-dom';
import { useStillOnPage } from './useStillOnPage';

let stillOnPage: () => boolean;
function Probe() {
  stillOnPage = useStillOnPage();
  return null;
}

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, '', '/');
});

it('routeur de l’application : l’adresse lue est celle du moment, avant tout nouveau rendu', () => {
  render(
    <BrowserRouter>
      <Probe />
    </BrowserRouter>,
  );
  expect(stillOnPage()).toBe(true);
  window.history.pushState(null, '', '/cartes');
  expect(stillOnPage()).toBe(false);
});

it('routeur sans historique lisible : erreur explicite plutôt qu’un comportement faux', () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  vi.spyOn(console, 'warn').mockImplementation(() => undefined);
  const router = createMemoryRouter([{ path: '/', element: <Probe />, errorElement: <Failure /> }]);
  const view = render(<RouterProvider router={router} />);
  expect(view.container).toHaveTextContent(/useStillOnPage.*React Router/);
});

function Failure() {
  return <p>{(useRouteError() as Error).message}</p>;
}

it('l’application reste sur BrowserRouter, sans basename, et diffère elle-même l’affichage', () => {
  const sources = import.meta.glob(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}', '!../test/**'], {
    query: '?raw',
    import: 'default',
    eager: true,
  }) as Record<string, string>;
  expect(sources['../main.tsx']).toMatch(/<BrowserRouter useTransitions=\{false\}>/);
  const all = Object.values(sources).join('\n');
  expect(all).not.toMatch(/createBrowserRouter|createHashRouter|<RouterProvider|<HashRouter/);
});
