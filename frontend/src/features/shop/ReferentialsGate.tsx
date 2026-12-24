import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useCommunes, useTrades, type Commune, type Trade } from './referentialsApi';

/** Charge les référentiels du formulaire : squelette, erreur avec « Réessayer », puis contenu. */
export function ReferentialsGate({
  extraPending = false,
  children,
}: {
  extraPending?: boolean;
  children: (refs: { communes: Commune[]; trades: Trade[] }) => ReactNode;
}) {
  const { t } = useTranslation();
  const communes = useCommunes();
  const trades = useTrades();
  // Des données gardées d'une visite précédente restent utilisables malgré un échec.
  const lost = (query: typeof communes | typeof trades) => query.isError && !query.data;
  const failed = lost(communes) ? communes : lost(trades) ? trades : undefined;

  if (failed) {
    return (
      <div>
        <p role="alert">{messageFor(failed.error)}</p>
        <RetryButton error={failed.error} onRetry={() => void failed.refetch()} />
      </div>
    );
  }
  if (!communes.data || !trades.data || extraPending) {
    return (
      <div role="status" aria-label={t('shop.form.loading')} aria-busy="true">
        <div className="skeleton" />
        <div className="skeleton" />
        <div className="skeleton" />
      </div>
    );
  }
  return <>{children({ communes: communes.data, trades: trades.data })}</>;
}
