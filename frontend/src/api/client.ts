/**
 * Client HTTP typé (openapi-fetch) au-dessus du schéma généré.
 * - jeton d'accès Bearer, rafraîchissement unique et partagé sur 401 de session ;
 * - toute réponse non 2xx devient une `ApiError` (voir errors.ts) ;
 * - délai maximal par requête ; nouvelles tentatives pour les seules requêtes idempotentes,
 *   jamais pour le rafraîchissement (un refresh rejoué est une réutilisation côté serveur).
 */
import createClient, { type Client } from 'openapi-fetch';
import { ApiError, CLIENT_ERROR_CODES, parseErrorResponse } from './errors';
import type { paths } from './generated/schema';
import type { TokenStore } from './tokens';

export type ApiClient = Client<paths>;

export interface ApiClientOptions {
  baseUrl: string;
  tokens: TokenStore;
  /** Appelé quand le serveur refuse définitivement la session (refresh invalide). */
  onSessionExpired: () => void;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  maxRetries?: number;
  sleep?: (ms: number) => Promise<void>;
}

const DEFAULT_TIMEOUT_MS = 20_000;
const DEFAULT_MAX_RETRIES = 2;
const RETRY_BASE_MS = 500;
const RETRYABLE_STATUS = new Set([502, 503, 504]);
const IDEMPOTENT = new Set(['GET', 'HEAD']);
/** Statuts dont la réponse ne peut pas porter de corps. */
const NULL_BODY_STATUS = new Set([204, 205, 304]);
/** 401 qui signifient « accès absent ou expiré » (le refresh invalide, lui, répond invalid_token). */
const SESSION_401_CODES = new Set(['token_not_valid', 'not_authenticated']);
const PUBLIC_AUTH_PATHS = ['/api/v1/auth/otp/', '/api/v1/auth/verify/', '/api/v1/auth/refresh/'];

const realSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Lit tout le corps, en abandonnant au signal même si le flux ne réagit pas à l'annulation. */
async function readBody(response: Response, signal: AbortSignal): Promise<Response> {
  const aborted = new Promise<never>((_, reject) => {
    const fail = () => reject(new Error('aborted'));
    if (signal.aborted) fail();
    else signal.addEventListener('abort', fail, { once: true });
  });
  const buffer = await Promise.race([response.arrayBuffer(), aborted]);
  const { status, statusText, headers } = response;
  return new Response(NULL_BODY_STATUS.has(status) ? null : buffer, {
    status,
    statusText,
    headers,
  });
}

export function createApiClient(options: ApiClientOptions): ApiClient {
  const { baseUrl, tokens, onSessionExpired } = options;
  const doFetch = options.fetchImpl ?? ((input, init) => fetch(input, init));
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const maxRetries = options.maxRetries ?? DEFAULT_MAX_RETRIES;
  const sleep = options.sleep ?? realSleep;

  /**
   * Une tentative réseau, avec délai maximal jusqu'à la fin de la lecture du corps. Ne lève jamais autre chose qu'une ApiError.
   * On appelle `fetch(url, init)` plutôt que `fetch(request)` : avec une Request en entrée,
   * certaines versions de Node (undici 21.0) et l'intercepteur de MSW perdent les en-têtes.
   * Les corps de cette API sont de petits JSON, la copie en mémoire est sans conséquence.
   */
  async function attempt(source: Request, token: string | null = null): Promise<Response> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const headers = new Headers(source.headers);
      if (token) headers.set('Authorization', `Bearer ${token}`);
      const hasBody = !IDEMPOTENT.has(source.method);
      const response = await doFetch(source.url, {
        method: source.method,
        headers,
        body: hasBody ? await source.arrayBuffer() : null,
        signal: controller.signal,
      });
      return await readBody(response, controller.signal);
    } catch {
      const timedOut = controller.signal.aborted;
      throw new ApiError({
        status: 0,
        code: timedOut ? CLIENT_ERROR_CODES.timeout : CLIENT_ERROR_CODES.network,
        message: timedOut ? 'Délai dépassé.' : 'Réseau indisponible.',
      });
    } finally {
      clearTimeout(timer);
    }
  }

  /** Envoie avec nouvelles tentatives si (et seulement si) la requête est idempotente. */
  async function send(base: Request, token: string | null): Promise<Response> {
    const retries = IDEMPOTENT.has(base.method) ? maxRetries : 0;
    for (let n = 0; ; n++) {
      const last = n >= retries;
      try {
        const response = await attempt(base.clone(), token);
        if (last || !RETRYABLE_STATUS.has(response.status)) return response;
      } catch (error) {
        if (last) throw error;
      }
      await sleep(RETRY_BASE_MS * 2 ** n);
    }
  }

  // Client dédié au rafraîchissement : une seule tentative, sans jeton ni logique de session.
  const refreshClient = createClient<paths>({
    baseUrl,
    fetch: async (request) => {
      const response = await attempt(request);
      if (!response.ok) throw await parseErrorResponse(response);
      return response;
    },
  });

  /** Rafraîchissement en cours, rattaché au jeton qu'il a envoyé. */
  let inflight: { refresh: string; done: Promise<void> } | null = null;

  /**
   * Un seul rafraîchissement par jeton. Sa réponse est ignorée si la session a changé pendant
   * qu'il était en vol (déconnexion, nouvelle connexion) : elle ne doit ni la ressusciter,
   * ni l'écraser, ni la fermer.
   */
  function refreshOnce(): Promise<void> {
    const refresh = tokens.getRefresh();
    if (!refresh) {
      return Promise.reject(
        new ApiError({ status: 401, code: 'invalid_token', message: 'Session absente.' }),
      );
    }
    if (inflight?.refresh === refresh) return inflight.done;

    const done = (async () => {
      try {
        const { data } = await refreshClient.POST('/api/v1/auth/refresh/', { body: { refresh } });
        if (data && tokens.getRefresh() === refresh) {
          tokens.set({ access: data.access, refresh: data.refresh });
        }
      } catch (error) {
        const current = tokens.getRefresh() === refresh;
        if (current && error instanceof ApiError && error.status === 401) {
          tokens.clear();
          onSessionExpired();
        }
        throw error;
      }
    })().finally(() => {
      if (inflight?.done === done) inflight = null;
    });
    inflight = { refresh, done };
    return done;
  }

  async function sessionErrorCode(response: Response): Promise<string | undefined> {
    try {
      const body: unknown = await response.clone().json();
      return (body as { code?: string }).code;
    } catch {
      return undefined;
    }
  }

  async function handle(request: Request): Promise<Response> {
    const { pathname } = new URL(request.url);
    const isPublic = PUBLIC_AUTH_PATHS.some((p) => pathname.endsWith(p));
    if (isPublic) {
      const response = await send(request, null);
      if (!response.ok) throw await parseErrorResponse(response);
      return response;
    }

    // Rechargement de page : refresh persisté mais accès perdu → on renouvelle d'abord.
    if (!tokens.getAccess() && tokens.getRefresh()) {
      await refreshOnce().catch(() => undefined);
    }
    const usedToken = tokens.getAccess();
    let response = await send(request, usedToken);

    if (response.status === 401 && tokens.getRefresh()) {
      const code = await sessionErrorCode(response);
      if (code && SESSION_401_CODES.has(code)) {
        // Un autre appel a peut-être déjà renouvelé le jeton pendant qu'on attendait.
        if (tokens.getAccess() === usedToken) await refreshOnce();
        response = await send(request, tokens.getAccess());
      }
    }

    if (!response.ok) throw await parseErrorResponse(response);
    return response;
  }

  return createClient<paths>({ baseUrl, fetch: handle });
}
