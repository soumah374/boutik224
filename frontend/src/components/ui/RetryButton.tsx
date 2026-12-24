import { LogIn, RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';
import { Button } from './Button';

interface Props {
  error: unknown;
  /** Relance la demande. Session perdue, elle mène à la connexion sans renvoyer de jeton. */
  onRetry: () => void;
  label?: string;
}

/** « Réessayer », ou « Se reconnecter » quand réessayer ne peut plus aboutir. */
export function RetryButton({ error, onRetry, label }: Props) {
  const { t } = useTranslation();
  const reconnect = needsReconnect(error);
  return (
    <Button variant="secondary" icon={reconnect ? LogIn : RefreshCw} onClick={onRetry}>
      {reconnect ? t('common.reconnect') : (label ?? t('common.retry'))}
    </Button>
  );
}
