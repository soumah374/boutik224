import { useTranslation } from 'react-i18next';
import { ApiError } from '../../api/errors';
import { formatPhone } from '../../lib/phone';
import { samePhone } from './phoneKey';
import { useSmsPending } from './useSmsChallenge';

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

/**
 * `current` : numéro de l'écran du code, s'il y en a un. L'invitation à saisir le SMS n'est faite
 * que si l'action correspondante existe, et disparaît avec le code.
 */
export function LateRequests({ requests, current }: { requests: LateRequest[]; current?: string }) {
  return requests.map((request) => (
    <LateNotice
      key={`${request.id}-${request.outcome}`}
      request={request}
      current={current ?? request.phone}
    />
  ));
}

function LateNotice({ request, current }: { request: LateRequest; current: string }) {
  const { t } = useTranslation();
  const { phone, outcome } = request;
  const usable = useSmsPending(phone);
  if (outcome === 'accepted' && !usable) return null;
  const elsewhere = outcome === 'accepted' && !samePhone(current, phone);
  return (
    <p role={outcome === 'accepted' || outcome === 'unknown' ? 'alert' : 'status'}>
      {t(`auth.late.${elsewhere ? 'sent' : outcome}`, { phone: formatPhone(phone) })}
    </p>
  );
}
