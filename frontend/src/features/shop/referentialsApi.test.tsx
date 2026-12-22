import { render, renderHook, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useState, type ReactNode } from 'react';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import { API, apiError, server } from '../../test/server';
import { exampleCategories, exampleCommunes, exampleTrades } from '../../test/shopMocks';
import { useCategories, useCommunes, useTrades } from './referentialsApi';

function setup() {
  const services = createServices({ baseUrl: API, storage: undefined, timeoutMs: 2000 });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AppProviders services={services}>{children}</AppProviders>
  );
  return wrapper;
}

describe('Référentiels', () => {
  it.each([
    ['communes', 'communes', useCommunes, exampleCommunes],
    ['métiers', 'trades', useTrades, exampleTrades],
    ['catégories', 'categories', useCategories, exampleCategories],
  ] as const)('charge les %s', async (_label, path, hook, expected) => {
    server.use(http.get(`${API}/api/v1/ref/${path}/`, () => HttpResponse.json(expected)));
    const { result } = renderHook(() => hook(), { wrapper: setup() });
    expect(result.current.isPending).toBe(true);
    await waitFor(() => expect(result.current.data).toEqual(expected));
  });

  it('ne les recharge pas à chaque affichage (cache mémoire partagé)', async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/ref/trades/`, () => {
        calls++;
        return HttpResponse.json(exampleTrades);
      }),
    );
    const Probe = () => <p>{useTrades().data?.length ?? 'chargement'}</p>;
    const Toggle = () => {
      const [on, setOn] = useState(true);
      return (
        <>
          <button onClick={() => setOn(!on)}>basculer</button>
          {on && <Probe />}
        </>
      );
    };
    const services = createServices({ baseUrl: API, storage: undefined, timeoutMs: 2000 });
    render(
      <AppProviders services={services}>
        <Toggle />
      </AppProviders>,
    );
    expect(await screen.findByText('6')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button'));
    await userEvent.click(screen.getByRole('button'));
    expect(screen.getByText('6')).toBeInTheDocument();
    expect(calls).toBe(1);
  });

  it("expose l'erreur et permet de réessayer", async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/api/v1/ref/communes/`, () => {
        calls++;
        return calls < 2
          ? HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 })
          : HttpResponse.json(exampleCommunes);
      }),
    );
    const { result } = renderHook(() => useCommunes(), { wrapper: setup() });
    await waitFor(() => expect(result.current.isError).toBe(true));
    await result.current.refetch();
    await waitFor(() => expect(result.current.data).toEqual(exampleCommunes));
  });
});
