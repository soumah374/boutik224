// @vitest-environment node
import { ApiError, messageFor, parseErrorResponse, waitText } from './errors';

const json = (body: unknown, status: number, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });

describe('parseErrorResponse', () => {
  it('reprend code, message et details du format commun', async () => {
    const err = await parseErrorResponse(
      json(
        {
          code: 'validation_error',
          message: 'Données invalides.',
          details: { phone: ['Invalide'] },
        },
        400,
      ),
    );
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(400);
    expect(err.code).toBe('validation_error');
    expect(err.message).toBe('Données invalides.');
    expect(err.details).toEqual({ phone: ['Invalide'] });
    expect(err.retryAfter).toBeUndefined();
  });

  it('lit Retry-After (secondes) sur un 429', async () => {
    const err = await parseErrorResponse(
      json({ code: 'rate_limited', message: 'Trop', details: {} }, 429, { 'Retry-After': '120' }),
    );
    expect(err.code).toBe('rate_limited');
    expect(err.retryAfter).toBe(120);
  });

  it('se rabat sur details.retry_after quand l’en-tête manque', async () => {
    const err = await parseErrorResponse(
      json({ code: 'rate_limited', message: 'Trop', details: { retry_after: 600 } }, 429),
    );
    expect(err.retryAfter).toBe(600);
  });

  it('ignore un Retry-After non numérique', async () => {
    const err = await parseErrorResponse(
      json({ code: 'rate_limited', message: 'Trop', details: {} }, 429, {
        'Retry-After': 'Wed, 21 Oct 2026 07:28:00 GMT',
      }),
    );
    expect(err.retryAfter).toBeUndefined();
  });

  it('produit une erreur générique pour un corps non JSON (proxy, 502)', async () => {
    const err = await parseErrorResponse(new Response('<html>Bad gateway</html>', { status: 502 }));
    expect(err.status).toBe(502);
    expect(err.code).toBe('http_error');
    expect(err.details).toEqual({});
  });
});

describe('messageFor', () => {
  it('donne un message français par code connu', () => {
    expect(messageFor(new ApiError({ status: 401, code: 'invalid_otp', message: 'x' }))).toBe(
      'Code incorrect ou expiré. Vérifiez les 6 chiffres. Après plusieurs erreurs ou quelques minutes, il faut un nouveau code.',
    );
    expect(messageFor(new ApiError({ status: 0, code: 'network_error', message: 'x' }))).toMatch(
      /connexion/i,
    );
    expect(messageFor(new ApiError({ status: 0, code: 'timeout', message: 'x' }))).toMatch(
      /trop de temps/i,
    );
  });

  it("indique l'attente restante pour rate_limited", () => {
    const err = new ApiError({ status: 429, code: 'rate_limited', message: 'x', retryAfter: 125 });
    expect(messageFor(err)).toBe('Trop de tentatives. Réessayez dans 3 minutes.');
    const short = new ApiError({ status: 429, code: 'rate_limited', message: 'x', retryAfter: 20 });
    expect(messageFor(short)).toBe('Trop de tentatives. Réessayez dans 20 secondes.');
    const none = new ApiError({ status: 429, code: 'rate_limited', message: 'x' });
    expect(messageFor(none)).toBe('Trop de tentatives. Réessayez dans quelques instants.');
  });

  it.each([
    [59, '59 secondes'],
    [3600, '60 minutes'],
    [3601, '2 heures'],
    [82796, '23 heures'],
    [86400, '24 heures'],
  ])('durée d’attente lisible : %i s', (seconds, text) => {
    expect(waitText(seconds)).toBe(text);
  });

  it('reprend le message du serveur pour un code inconnu, sinon un message neutre', () => {
    expect(messageFor(new ApiError({ status: 409, code: 'autre', message: 'Déjà fait.' }))).toBe(
      'Déjà fait.',
    );
    expect(messageFor(new Error('boom'))).toBe('Une erreur est survenue. Réessayez.');
  });
});

it('not_professional hors de la création de vitrine : le message ne parle pas de vitrine', () => {
  const error = new ApiError({ status: 403, code: 'not_professional', message: 'x' });
  expect(messageFor(error)).toBe('Cette action est réservée aux comptes professionnels.');
});
