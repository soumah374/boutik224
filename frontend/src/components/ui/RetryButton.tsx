import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';

interface Props {
  error: unknown;
  /** Relance la demande. Session perdue, elle mène à la connexion sans renvoyer de jeton. */
  onRetry: () => void;
  label?: string;
}

/** « Réessayer », ou « Se reconnecter » quand réessayer ne peut plus aboutir. */
export function RetryButton({ error, onRetry, label }: Props) {
  const { t } = useTranslation();
  return (
    <button type="button" onClick={onRetry}>
      {needsReconnect(error) ? t('common.reconnect') : (label ?? t('common.retry'))}
    </button>
  );
}
