/**
 * Format d'erreur commun de l'API (`ErrorResponse {code, message, details}`) et messages
 * affichés à l'utilisateur. Seul module qui connaît ce format.
 */
import type { components } from './generated/schema';

type ErrorBody = components['schemas']['ErrorResponse'];

/** Codes produits par le client lui-même (pas par le serveur). */
export const CLIENT_ERROR_CODES = {
  network: 'network_error',
  timeout: 'timeout',
  http: 'http_error',
} as const;

export interface ApiErrorInit {
  status: number;
  code: string;
  message: string;
  details?: Record<string, unknown>;
  /** Secondes à attendre avant de réessayer (429). */
  retryAfter?: number;
  /** Session au sort inconnu : réessayer la fermerait, il faut se reconnecter. */
  reconnect?: boolean;
  /** Refresh au sort inconnu, renvoyable : réessayer sans attendre garde la session. */
  resumable?: boolean;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly retryAfter?: number;
  readonly reconnect: boolean;
  readonly resumable: boolean;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.details = init.details ?? {};
    this.reconnect = init.reconnect ?? false;
    this.resumable = init.resumable ?? false;
    if (init.retryAfter !== undefined) this.retryAfter = init.retryAfter;
  }
}

function isErrorBody(value: unknown): value is ErrorBody {
  if (typeof value !== 'object' || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.code === 'string' && typeof v.message === 'string';
}

function parseSeconds(value: unknown): number | undefined {
  if (typeof value === 'number' && Number.isFinite(value) && value >= 0) return value;
  if (typeof value === 'string' && /^\d+$/.test(value.trim())) return Number(value);
  return undefined;
}

/** Convertit une réponse HTTP en erreur, quel que soit son corps (JSON conforme ou non). */
export async function parseErrorResponse(response: Response): Promise<ApiError> {
  let body: unknown;
  try {
    body = JSON.parse(await response.text());
  } catch {
    body = undefined;
  }
  const retryAfter =
    parseSeconds(response.headers.get('Retry-After')) ??
    (isErrorBody(body) ? parseSeconds(body.details?.retry_after) : undefined);
  const base = { status: response.status, ...(retryAfter !== undefined && { retryAfter }) };
  if (isErrorBody(body)) {
    return new ApiError({ ...base, code: body.code, message: body.message, details: body.details });
  }
  return new ApiError({
    ...base,
    code: CLIENT_ERROR_CODES.http,
    message: `Réponse inattendue du serveur (${response.status}).`,
  });
}

/** Durée d'attente lisible : secondes, minutes puis heures (au-delà d'une heure), arrondies au-dessus. */
export function waitText(seconds: number | undefined): string {
  if (seconds === undefined) return 'quelques instants';
  if (seconds < 60) return `${seconds} seconde${seconds > 1 ? 's' : ''}`;
  if (seconds > 3600) return `${Math.ceil(seconds / 3600)} heures`;
  const minutes = Math.ceil(seconds / 60);
  return `${minutes} minute${minutes > 1 ? 's' : ''}`;
}

const MESSAGES: Record<string, string> = {
  invalid_otp:
    'Code incorrect ou expiré. Vérifiez les 6 chiffres. Après plusieurs erreurs ou quelques minutes, il faut un nouveau code.',
  validation_error: 'Certaines informations sont incorrectes. Vérifiez et réessayez.',
  account_disabled: 'Ce compte est désactivé. Contactez le support.',
  otp_unavailable: "L'envoi du code est momentanément impossible. Réessayez dans un instant.",
  invalid_token: 'Votre session a expiré. Reconnectez-vous.',
  not_authenticated: 'Connectez-vous pour continuer.',
  permission_denied: "Vous n'avez pas le droit de faire cela.",
  [CLIENT_ERROR_CODES.network]: 'Pas de connexion. Vérifiez votre réseau et réessayez.',
  [CLIENT_ERROR_CODES.timeout]: 'Le réseau met trop de temps à répondre. Réessayez.',
};

/** Vitrines (FE-003). */
const SHOP_MESSAGES: Record<string, string> = {
  not_professional: 'Cette action est réservée aux comptes professionnels.',
  shop_exists: 'Vous avez déjà une vitrine.',
  not_owner: "Vous n'êtes pas le propriétaire de cette vitrine.",
};

/** Accord sur les textes (BE-075). */
const LEGAL_MESSAGES: Record<string, string> = {
  legal_version_outdated: 'Le texte a changé. Relisez-le, puis donnez de nouveau votre accord.',
  legal_document_missing: 'Il manque un accord. Relisez les textes, puis recommencez.',
  legal_not_published: 'Aucun texte n’est en ligne pour le moment.',
};

const GENERIC = 'Une erreur est survenue. Réessayez.';
const RECONNECT =
  "Votre session n'a pas pu être renouvelée. Par sécurité, il faut vous reconnecter avec un nouveau code.";

const RESUME = 'Réessayez tout de suite, sinon il faudra vous reconnecter.';

/** Vrai quand « Réessayer » ne peut plus aboutir (voir `refreshOnce` dans client.ts). */
export const needsReconnect = (error: unknown): boolean =>
  error instanceof ApiError && error.reconnect;

/** Message en français, adapté à l'affichage, pour n'importe quelle erreur. */
export function messageFor(error: unknown): string {
  if (!(error instanceof ApiError)) return GENERIC;
  if (error.reconnect) return RECONNECT;
  if (error.code === 'rate_limited') {
    return `Trop de tentatives. Réessayez dans ${waitText(error.retryAfter)}.`;
  }
  if (error.resumable) {
    const cause =
      error.status >= 500 ? 'Le service rencontre un problème.' : 'La connexion a coupé.';
    return `${cause} ${RESUME}`;
  }
  const known = MESSAGES[error.code] ?? SHOP_MESSAGES[error.code] ?? LEGAL_MESSAGES[error.code];
  if (known) return known;
  if (error.status >= 500) return 'Le service rencontre un problème. Réessayez plus tard.';
  return error.code === CLIENT_ERROR_CODES.http || !error.message ? GENERIC : error.message;
}

/** Comme `messageFor`, pour la vérification du code : son 503 ne concerne aucun envoi. */
export function verifyMessageFor(error: unknown): string {
  if (error instanceof ApiError && error.code === 'otp_unavailable') {
    return 'La vérification est momentanément impossible. Gardez votre code et réessayez dans un instant.';
  }
  return messageFor(error);
}

/** Messages d'erreur par champ d'un 400 `validation_error` (`details: {champ: [messages]}`). */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.code !== 'validation_error') return {};
  const result: Record<string, string> = {};
  for (const [field, value] of Object.entries(error.details)) {
    const first = Array.isArray(value) ? value[0] : value;
    if (typeof first === 'string') result[field] = first;
  }
  return result;
}

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

/**
 * La demande d'écriture a pu être traitée : réponse perdue, illisible ou erreur du serveur. Avant
 * d'annoncer un échec, relire l'état.
 */
export const mayHaveSucceeded = (error: unknown): boolean =>
  !(error instanceof ApiError) ||
  (!error.reconnect && !error.resumable && (error.status === 0 || error.status >= 500));
