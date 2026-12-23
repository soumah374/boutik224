/**
 * Client HTTP typé (openapi-fetch) au-dessus du schéma généré.
 * - jeton d'accès Bearer, rafraîchissement unique et partagé sur 401 de session ;
 * - un refresh token parti n'est jamais renvoyé, sauf refus certain avant sa consommation ;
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
/** Routes publiques du contrat : ni jeton ni rafraîchissement, pour qu'un visiteur les lise. */
const PUBLIC_PATHS = [
  '/api/v1/auth/otp/',
  '/api/v1/auth/verify/',
  '/api/v1/auth/refresh/',
  '/api/v1/ref/categories/',
  '/api/v1/ref/communes/',
  '/api/v1/ref/trades/',
];

/**
 * La vitrine publique se lit comme un visiteur : une session périmée ne doit ni l'empêcher ni se
 * perdre à cette occasion. La modification (PATCH) garde son jeton.
 */
const PUBLIC_SHOP = /\/api\/v1\/shops\/\d+\/$/;

/** Refus prononcés avant toute rotation (corps invalide, quota) : le jeton reste valable. */
const REFRESH_REFUSED_UNUSED = new Set([400, 429]);

const sessionGone = () =>
  new ApiError({ status: 401, code: 'invalid_token', message: 'Session absente.' });

/** Un 200 sans les deux jetons ne permet pas la rotation. */
function isTokenPair(data: unknown): data is { access: string; refresh: string } {
  const pair = data as { access?: unknown; refresh?: unknown } | undefined;
  return [pair?.access, pair?.refresh].every((token) => typeof token === 'string' && token !== '');
}

/** La même erreur, marquée : le jeton a pu être consommé, il faudra se reconnecter. */
function unconfirmed(cause: unknown): ApiError {
  const { status, code, message, details, retryAfter } =
    cause instanceof ApiError
      ? cause
      : new ApiError({ status: 0, code: CLIENT_ERROR_CODES.http, message: 'Réponse illisible.' });
  return new ApiError({
    status,
    code,
    message,
    details,
    reconnect: true,
    ...(retryAfter !== undefined && { retryAfter }),
  });
}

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

  /** Dernier rafraîchissement au sort inconnu. */
  let lost: { refresh: string; error: ApiError } | null = null;

  function endSession() {
    tokens.clear();
    onSessionExpired();
  }

  /** Envoie le refresh et applique la réponse, si la session n'a pas changé entre-temps. */
  async function rotate(refresh: string): Promise<void> {
    // Noté avant l'envoi : quoi qu'il arrive ensuite, le serveur a pu consommer ce jeton.
    tokens.setRefreshSent(true);
    try {
      const { data } = await refreshClient.POST('/api/v1/auth/refresh/', { body: { refresh } });
      if (tokens.getRefresh() !== refresh) return;
      if (!isTokenPair(data)) throw unconfirmed(undefined);
      tokens.rotate({ access: data.access, refresh: data.refresh });
    } catch (error) {
      if (tokens.getRefresh() !== refresh) throw error;
      const status = error instanceof ApiError ? error.status : 0;
      if (status === 401) endSession();
      else if (REFRESH_REFUSED_UNUSED.has(status)) tokens.setRefreshSent(false);
      else {
        lost = { refresh, error: unconfirmed(error) };
        throw lost.error;
      }
      throw error;
    }
  }

  /**
   * Un seul rafraîchissement par jeton. Sa réponse est ignorée si la session a changé pendant
   * qu'il était en vol (déconnexion, nouvelle connexion) : elle ne doit ni la ressusciter,
   * ni l'écraser, ni la fermer.
   *
   * Sort inconnu (coupure, délai, corps tronqué ou inexploitable, 5xx) : la session est
   * conservée le temps d'afficher qu'il faut se reconnecter, puis fermée à la demande suivante,
   * sans renvoyer le jeton. Le rejouer serait traité comme un vol par le serveur
   * (`/auth/refresh/`, schema.yml).
   */
  function refreshOnce(): Promise<void> {
    const refresh = tokens.getRefresh();
    if (!refresh) return Promise.reject(sessionGone());
    if (inflight?.refresh === refresh) return inflight.done;
    // Hors ligne avéré : rien ne part, le jeton reste utilisable au retour du réseau.
    if (globalThis.navigator?.onLine === false) {
      return Promise.reject(
        new ApiError({ status: 0, code: CLIENT_ERROR_CODES.network, message: 'Hors ligne.' }),
      );
    }
    if (tokens.isRefreshSent()) {
      endSession();
      return Promise.reject(sessionGone());
    }

    const done: Promise<void> = rotate(refresh).finally(() => {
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
    const isPublic =
      PUBLIC_PATHS.some((p) => pathname.endsWith(p)) ||
      (request.method === 'GET' && PUBLIC_SHOP.test(pathname));
    if (isPublic) {
      const response = await send(request, null);
      if (!response.ok) throw await parseErrorResponse(response);
      return response;
    }

    const lostBefore = lost;
    const session = tokens.sessionId();
    const sameSession = () => tokens.sessionId() === session;
    // Rechargement de page : refresh persisté mais accès perdu → on renouvelle d'abord.
    // Un échec remonte tel quel : la requête ne part pas sans jeton.
    if (!tokens.getAccess() && tokens.getRefresh()) await refreshOnce();
    const usedToken = sameSession() ? tokens.getAccess() : null;
    let response = await send(request, usedToken);

    // Jamais de rejeu au nom d'une autre session que celle qui a émis la requête.
    if (response.status === 401 && tokens.getRefresh() && sameSession()) {
      const code = await sessionErrorCode(response);
      if (code && SESSION_401_CODES.has(code)) {
        // 401 arrivé après l'échec du refresh : même erreur, la session reste le temps de la lire.
        if (lost && lost !== lostBefore && lost.refresh === tokens.getRefresh()) throw lost.error;
        // Un autre appel a peut-être déjà renouvelé le jeton pendant qu'on attendait.
        if (tokens.getAccess() === usedToken) await refreshOnce();
        if (sameSession()) response = await send(request, tokens.getAccess());
      }
    }

    if (!response.ok) throw await parseErrorResponse(response);
    return response;
  }

  return createClient<paths>({ baseUrl, fetch: handle });
}
