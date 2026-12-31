/** Pourquoi un compte ne peut pas créer de vitrine (403 de `POST /shops/`, BE-068 §5). */
import { ApiError } from '../../api/errors';

const SERVER_REASONS = ['team', 'ambassador', 'removed_by_admin'] as const;

export type Refusal = (typeof SERVER_REASONS)[number] | 'disabled' | 'other';

/** Refus que le rôle suffit à connaître, avant toute saisie. */
export function roleRefusal(role: string | undefined): Refusal | undefined {
  if (role === 'ambassador') return 'ambassador';
  if (role === 'moderator' || role === 'admin') return 'team';
  return undefined;
}

/** Refus définitif rendu par le serveur ; `undefined` pour toute autre erreur. */
export function serverRefusal(error: unknown): Refusal | undefined {
  if (!(error instanceof ApiError) || error.status !== 403) return undefined;
  if (error.code === 'account_disabled') return 'disabled';
  if (error.code !== 'not_professional') return undefined;
  return SERVER_REASONS.find((reason) => reason === error.details.reason) ?? 'other';
}
