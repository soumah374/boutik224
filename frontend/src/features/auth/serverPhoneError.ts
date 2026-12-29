import { ApiError } from '../../api/errors';

/** Message précis du serveur quand il refuse le numéro (400). */
export function serverPhoneError(error: unknown): string | undefined {
  if (!(error instanceof ApiError) || error.code !== 'validation_error') return undefined;
  const first = (error.details.phone as unknown[] | undefined)?.[0];
  return typeof first === 'string' ? first : undefined;
}
