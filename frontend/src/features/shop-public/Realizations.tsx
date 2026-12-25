import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { TradeIcon } from '../home/tradeIcons';
import { RealizationCards, RealizationSection } from './RealizationCards';
import { useRealizations } from './useRealizations';

interface Props {
  shopId: number;
  /** Métier principal : son pictogramme remplace une photo illisible. */
  trade?: string | undefined;
  /** Vrai sur « Ma vitrine » : la galerie se lit avec la session, même non publiée. */
  asOwner: boolean;
}

/** Les réalisations d'une vitrine de l'API ; rien quand il n'y en a aucune. */
export function Realizations({ shopId, trade, asOwner }: Props) {
  const { t } = useTranslation();
  const online = useOnline();
  const { data, error, isError, refetch } = useRealizations(shopId, asOwner);

  if (data) {
    if (data.length === 0) return null;
    return (
      <RealizationSection>
        <RealizationCards items={data} icon={<TradeIcon code={trade ?? ''} />} />
      </RealizationSection>
    );
  }
  // Les photos ne sont pas gardées sur le téléphone : sans réseau, la demande attend.
  if (!online) {
    return (
      <RealizationSection>
        <p>{t('publicShop.realizationsOffline')}</p>
      </RealizationSection>
    );
  }
  if (isError) {
    return (
      <RealizationSection>
        <p role="alert">{messageFor(error)}</p>
        <RetryButton error={error} onRetry={() => void refetch()} />
      </RealizationSection>
    );
  }
  return <Skeleton lines={3} label={t('publicShop.realizationsLoading')} />;
}
