/**
 * Client HTTP typé (openapi-fetch) au-dessus du schéma généré.
 * - jeton d'accès Bearer, rafraîchissement unique et partagé sur 401 de session ;
 * - un refresh au sort inconnu n'est renvoyé que dans une fenêtre courte, à intervalles imposés,
 *   sous un verrou commun aux onglets (voir resend.ts) ; refus certain avant consommation mis à part ;
 *   tant qu'un envoi est en attente, l'heure est revérifiée quand la page est cachée ou s'en va ;
 * - toute réponse non 2xx devient une `ApiError` (voir errors.ts) ;
 * - délai maximal par requête ; nouvelles tentatives des requêtes idempotentes, le
 *   rafraîchissement suivant ses propres règles (rejoué trop tard, c'est une réutilisation).
 */
import createClient, { type Client } from 'openapi-fetch';
import { ApiError, CLIENT_ERROR_CODES, parseErrorResponse } from './errors';
import type { paths } from './generated/schema';
import {
  AUTO_RESENDS,
  createSendClock,
  MAX_AUTO_WAIT_MS,
  nextSendAt,
  resendWindowMs,
} from './resend';
import { withSessionLock } from './sessionLock';
import { SENT_KEY, type SentRefresh, type TokenStore } from './tokens';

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
/** 401 du contrat sur une route protégée : accès refusé, quelle qu'en soit la cause, ou absent. */
const SESSION_401_CODES = new Set(['invalid_token', 'not_authenticated']);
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

/**
 * Signalement de fréquentation (FE-023), envoyé en arrière-plan : il prend le jeton d'accès en
 * mémoire s'il y en a un, et ne rafraîchit jamais. Un compteur ne vaut pas une session, qu'une
 * rotation coupée par le passage à l'appel ou à WhatsApp pourrait faire perdre.
 */
const INTERACTIONS = /\/api\/v1\/shops\/\d+\/interactions\/$/;

/** Refus prononcés avant toute rotation (corps invalide, quota) : le jeton reste valable. */
const REFRESH_REFUSED_UNUSED = new Set([400, 429]);

const sessionGone = () =>
  new ApiError({ status: 401, code: 'invalid_token', message: 'Session absente.' });

/** Un 200 sans les deux jetons ne permet pas la rotation. */
function isTokenPair(data: unknown): data is { access: string; refresh: string } {
  const pair = data as { access?: unknown; refresh?: unknown } | undefined;
  return [pair?.access, pair?.refresh].every((token) => typeof token === 'string' && token !== '');
}

/** La même erreur, marquée : le jeton a pu être consommé. `resumable` : il peut encore repartir. */
function unconfirmed(cause: unknown, resumable = false): ApiError {
  const { status, code, message, details, retryAfter } =
    cause instanceof ApiError
      ? cause
      : new ApiError({ status: 0, code: CLIENT_ERROR_CODES.http, message: 'Réponse illisible.' });
  return new ApiError({
    status,
    code,
    message,
    details,
    resumable,
    reconnect: !resumable,
    ...(retryAfter !== undefined && { retryAfter }),
  });
}

const isOffline = () => globalThis.navigator?.onLine === false;

/** Un autre onglet attend peut-être encore la réponse : réessayer dans un instant. */
const stillWaiting = () =>
  new ApiError({ status: 0, code: CLIENT_ERROR_CODES.timeout, message: 'Délai dépassé.' });

const offline = (resumable = false) =>
  new ApiError({ status: 0, code: CLIENT_ERROR_CODES.network, message: 'Hors ligne.', resumable });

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
        keepalive: source.keepalive,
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

  /** Rafraîchissement en cours, rattaché à la session qui l'a demandé. */
  let inflight: { session: number; done: Promise<void> } | null = null;

  /** Dernier rafraîchissement au sort inconnu. */
  let lost: { refresh: string; error: ApiError } | null = null;

  const windowMs = resendWindowMs(timeoutMs);
  const sendClock = createSendClock();

  /** Voir resend.ts : un nombre, ou le doute. */
  const sinceFirstSend = ({ first, seen }: Exclude<SentRefresh, 'unknown'>) =>
    sendClock(first, seen);

  /**
   * Tant qu'un envoi est en attente : note le dernier instant vu, même après un saut en avant, pour
   * qu'un retour en arrière se voie ensuite (une veille le masquerait sinon). Heure reculée ou fenêtre
   * passée, le doute est écrit, et ni un rechargement ni une heure remise ne le lèveront.
   * Sans minuterie : la page est regardée quand elle est cachée, revient ou s'en va. Sans Web Locks,
   * rien n'est jamais renvoyé, donc rien à suivre.
   */
  function noteSent() {
    const sent = globalThis.navigator?.locks ? tokens.getSent() : null;
    if (!sent || sent === 'unknown') return followPage(false);
    const elapsed = sinceFirstSend(sent);
    const over = elapsed === 'setBack' || (elapsed !== null && elapsed >= windowMs);
    // Ne redescend jamais : de petits reculs tolérés s'additionneraient sinon de page en page.
    tokens.markSeen(sent.first, over ? null : Math.max(sent.seen ?? 0, Date.now()));
    followPage(!over);
  }

  /** Un autre onglet a pu écrire depuis le dernier regard. */
  function checkSent() {
    tokens.sync();
    noteSent();
  }

  function followPage(on: boolean) {
    const change = on ? 'addEventListener' : 'removeEventListener';
    globalThis.window?.[change]('pagehide', checkSent);
    globalThis.document?.[change]('visibilitychange', checkSent);
  }

  // Envoi laissé par une page précédente, ou noté par un autre onglet : l'heure est prise dès
  // maintenant, pour voir un recul à venir.
  checkSent();
  globalThis.window?.addEventListener('storage', ({ key }: StorageEvent) => {
    if (key === SENT_KEY) checkSent();
  });

  function endSession() {
    tokens.clear();
    noteSent();
    onSessionExpired();
  }

  /**
   * Temps écoulé depuis le premier envoi et attente avant le prochain, si le jeton courant, déjà
   * parti, peut repartir ; sinon `null`. Un refus dû au temps est définitif : reculer l'horloge ne
   * le lèvera pas.
   */
  function resendSlot(exclusive: boolean): { elapsed: number; wait: number } | null {
    const sent = tokens.getSent();
    if (!exclusive || !sent || sent === 'unknown') return null;
    const elapsed = sinceFirstSend(sent);
    if (typeof elapsed === 'number' && elapsed < windowMs && sent.notBefore < windowMs) {
      return { elapsed, wait: Math.max(0, sent.notBefore - elapsed) };
    }
    tokens.setSent('unknown');
    return null;
  }

  /**
   * Sans verrou, un envoi noté par un autre onglet depuis moins que la durée d'une requête est
   * peut-être encore en vol : on attend sa réponse, sans l'envoyer ni fermer la session.
   */
  function maybeInFlightElsewhere(exclusive: boolean, refresh: string): boolean {
    const sent = tokens.getSent();
    if (exclusive || !sent || sent === 'unknown' || lost?.refresh === refresh) return false;
    const elapsed = sinceFirstSend(sent);
    return typeof elapsed === 'number' && elapsed < timeoutMs;
  }

  /** Note l'envoi avant qu'il parte : quoi qu'il arrive, le serveur a pu consommer ce jeton. */
  function recordSend(): number {
    const sent = tokens.getSent();
    const previous =
      sent && sent !== 'unknown' ? sent : { first: Date.now(), count: 0, notBefore: 0 };
    const { first } = previous;
    const count = previous.count + 1;
    // Arrondi par défaut : au plus proche, l'attente du créneau pouvait dépasser l'écart prévu d'une
    // fraction de milliseconde, donc l'attente automatique maximale, et le renvoi était sauté.
    const known = sinceFirstSend(previous);
    const elapsed = typeof known === 'number' ? Math.floor(known) : 0;
    tokens.setSent({ first, count, notBefore: nextSendAt(count, elapsed, windowMs) });
    noteSent();
    return count;
  }

  /** Un envoi ; la réponse est appliquée si la session n'a pas changé entre-temps. */
  async function sendRefresh(refresh: string): Promise<void> {
    const { data } = await refreshClient.POST('/api/v1/auth/refresh/', { body: { refresh } });
    tokens.sync();
    if (tokens.getRefresh() !== refresh) return;
    if (!isTokenPair(data)) throw unconfirmed(undefined);
    tokens.rotate({ access: data.access, refresh: data.refresh });
    noteSent();
  }

  /**
   * Envoie le jeton courant ; au sort inconnu (coupure, délai, corps tronqué ou inexploitable,
   * 5xx), le renvoie aux créneaux de resend.ts. Sinon la session est conservée le temps d'afficher
   * ce qu'il faut faire, puis fermée à la demande suivante, sans renvoi.
   */
  async function rotate(exclusive: boolean): Promise<void> {
    const session = tokens.sessionId();
    const refresh = tokens.getRefresh();
    if (!refresh) throw sessionGone();
    /** Ni déconnexion, ni autre connexion, ni rotation ailleurs depuis le départ. */
    const unchanged = () => {
      tokens.sync();
      return tokens.sessionId() === session && tokens.getRefresh() === refresh;
    };

    let slot = resendSlot(exclusive);
    if (tokens.getSent() && !slot) {
      if (isOffline()) throw offline();
      if (maybeInFlightElsewhere(exclusive, refresh)) throw stillWaiting();
      endSession();
      throw sessionGone();
    }
    if (isOffline()) throw offline(slot !== null);

    let failure: unknown;
    for (let retry = 0; ; retry++) {
      // Jeton déjà parti : son créneau d'abord, puis tout est revérifié (veille, réseau, session).
      if (slot && slot.wait > 0) {
        await sleep(Math.ceil(slot.wait));
        if (!unchanged()) {
          if (failure) throw failure;
          return;
        }
        if (isOffline() || !resendSlot(exclusive)) break;
      }
      const count = recordSend();
      try {
        return await sendRefresh(refresh);
      } catch (error) {
        if (!unchanged()) throw error;
        failure = error;
        slot = afterFailure(error, count, exclusive);
        // Un 400 se répéterait à l'identique : pas de renvoi de soi-même.
        const invalid = error instanceof ApiError && error.status === 400;
        // Par défaut : une attente imposée de 3 s dépasse 3000 d'une fraction de milliseconde.
        const tooLong = slot !== null && Math.floor(slot.wait) > MAX_AUTO_WAIT_MS;
        if (!slot || invalid || retry >= AUTO_RESENDS || tooLong) break;
      }
    }
    const resumable = resendSlot(exclusive) !== null;
    // Rien n'a été envoyé par cette demande : réseau perdu, ou fenêtre passée pendant l'attente.
    if (!failure) throw isOffline() ? offline(resumable) : unconfirmed(undefined, resumable);
    lost = { refresh, error: unconfirmed(failure, resumable) };
    throw lost.error;
  }

  /**
   * Créneau du renvoi après un envoi en échec, ou `null` s'il n'y en aura plus. Lève l'erreur telle
   * quelle quand le sort du jeton est connu (session refusée, ou jeton intact).
   */
  function afterFailure(
    error: unknown,
    count: number,
    exclusive: boolean,
  ): { elapsed: number; wait: number } | null {
    const { status, retryAfter = 0 } =
      error instanceof ApiError ? error : { status: 0, retryAfter: 0 };
    if (status === 401) {
      endSession();
      throw error;
    }
    // Refus avant rotation : sans envoi antérieur (tous comptés), le jeton est intact.
    if (count === 1 && REFRESH_REFUSED_UNUSED.has(status)) {
      tokens.setSent(null);
      throw error;
    }
    const slot = resendSlot(exclusive);
    const sent = tokens.getSent();
    if (!slot || !sent || sent === 'unknown' || retryAfter === 0) return slot;
    // Le serveur impose une attente : notée pour toutes les demandes, ou définitive.
    const notBefore = Math.max(sent.notBefore, Math.ceil(slot.elapsed + retryAfter * 1000));
    if (notBefore >= windowMs) {
      tokens.setSent('unknown');
      return null;
    }
    tokens.setSent({ ...sent, notBefore });
    return resendSlot(exclusive);
  }

  /**
   * Un seul rafraîchissement par session dans l'onglet, et un seul à la fois entre les onglets de la
   * session. La réponse est ignorée si la session a changé pendant qu'elle était attendue : elle ne
   * doit ni la ressusciter, ni l'écraser, ni la fermer.
   */
  function refreshOnce(): Promise<void> {
    if (!tokens.getRefresh()) return Promise.reject(sessionGone());
    const session = tokens.sessionId();
    if (inflight?.session === session) return inflight.done;
    // Hors ligne avéré : rien ne part, le jeton reste utilisable au retour du réseau.
    if (isOffline()) {
      return Promise.reject(offline(resendSlot(Boolean(navigator.locks)) !== null));
    }

    const lock = `boutik224.refresh:${tokens.sessionMarker() ?? ''}`;
    const done: Promise<void> = withSessionLock(lock, timeoutMs, async (exclusive) => {
      // Pendant l'attente du verrou, un autre onglet a pu renouveler, ou changer de session.
      tokens.sync();
      if (tokens.sessionId() === session) await rotate(exclusive);
    }).finally(() => {
      if (inflight?.done === done) inflight = null;
    });
    inflight = { session, done };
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
      // `credentials: 'omit'` : lecture en visiteur d'une route qui sert aussi à son propriétaire.
      (request.method === 'GET' && (PUBLIC_SHOP.test(pathname) || request.credentials === 'omit'));
    const background = request.method === 'POST' && INTERACTIONS.test(pathname);
    if (isPublic || background) {
      const response = await send(request, background ? tokens.getAccess() : null);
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
