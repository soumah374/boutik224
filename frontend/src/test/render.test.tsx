/** Ce qu'un test laisse en attente ne doit pas partir pendant le suivant (QA BE-013-b). */
import { delay, http, HttpResponse } from 'msw';
import '../i18n';
import { renderWithServices } from './render';
import { API, apiError, server } from './server';

let calls = 0;
beforeEach(() =>
  server.use(
    http.get(`${API}/api/v1/me/`, () => {
      calls++;
      return HttpResponse.json(apiError('unavailable', 'x'), { status: 503 });
    }),
  ),
);

it('un GET en échec attend une nouvelle tentative quand le test finit', async () => {
  const { services } = renderWithServices(<p />);
  void services.api.GET('/api/v1/me/').catch(() => undefined);
  await vi.waitFor(() => expect(calls).toBe(1));
  await delay(20);
});

it('cette tentative ne part pas dans le test suivant', async () => {
  calls = 0;
  await delay(700);
  expect(calls).toBe(0);
});
