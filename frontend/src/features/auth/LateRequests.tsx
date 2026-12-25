import { useTranslation } from 'react-i18next';
import { ApiError } from '../../api/errors';
import { formatPhone } from '../../lib/phone';

/** Demande de SMS que la personne n'a pas attendue avant de saisir un code déjà reçu. */
export interface LateRequest {
  id: number;
  phone: string;
  outcome: 'pending' | 'accepted' | 'refused' | 'unknown';
}

/**
 * 400 et 429 sont refusés avant la création d'un code. Pour tout le reste (503, réseau, délai), le
 * serveur a pu remplacer le code avant d'échouer : on n'affirme rien.
 */
export function lateOutcome(error: unknown): LateRequest['outcome'] {
  if (!error) return 'accepted';
  if (error instanceof ApiError && (error.status === 400 || error.status === 429)) return 'refused';
  return 'unknown';
}

export function LateRequests({ requests }: { requests: LateRequest[] }) {
  const { t } = useTranslation();
  return requests.map(({ id, phone, outcome }) => (
    <p
      key={`${id}-${outcome}`}
      role={outcome === 'accepted' || outcome === 'unknown' ? 'alert' : 'status'}
    >
      {t(`auth.late.${outcome}`, { phone: formatPhone(phone) })}
    </p>
  ));
}
