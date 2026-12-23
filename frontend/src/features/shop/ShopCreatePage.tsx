import { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { ApiError, messageFor, needsReconnect } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { ReferentialsGate } from './ReferentialsGate';
import { ShopForm } from './ShopForm';
import { useCreateShop, useMyShop } from './shopApi';
import { createPayload, emptyValues } from './formModel';

/** Signale que son contenu a été affiché. */
function OnShown({ run }: { run: () => void }) {
  useEffect(run, [run]);
  return null;
}

export default function ShopCreatePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const create = useCreateShop();
  const initial = useMemo(emptyValues, []);
  // Les référentiels sont publics : c'est cet appel qui révèle une session à renouveler, avant
  // que la personne remplisse un formulaire qu'elle ne pourrait pas envoyer.
  const mine = useMyShop();
  const online = useOnline();
  // Une coupure ou une relecture ne retire jamais un formulaire déjà ouvert : la saisie serait
  // perdue.
  const [opened, setOpened] = useState(false);
  const markOpened = useCallback(() => setOpened(true), []);
  const unknown = !opened && mine.data === undefined;

  if (unknown && !online) {
    return (
      <main>
        <h1>{t('shop.form.createTitle')}</h1>
        <p role="status">{t('shop.form.offline')}</p>
      </main>
    );
  }
  if (unknown && needsReconnect(mine.error)) {
    return (
      <main>
        <p role="alert">{messageFor(mine.error)}</p>
        <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />
      </main>
    );
  }

  return (
    <main>
      <h1>{t('shop.form.createTitle')}</h1>
      <ReferentialsGate extraPending={!opened && mine.isPending}>
        {({ communes, trades }) => (
          <>
            <OnShown run={markOpened} />
            <ShopForm
              initial={initial}
              communes={communes}
              trades={trades}
              submitLabel={t('shop.form.create')}
              pendingLabel={t('shop.form.creating')}
              onSubmit={async (values) => {
                try {
                  await create.mutateAsync(createPayload(values));
                } catch (error) {
                  if (error instanceof ApiError && error.code === 'shop_exists') {
                    navigate('/vitrine', { replace: true, state: { notice: 'exists' } });
                    return;
                  }
                  throw error;
                }
                navigate('/vitrine', { replace: true, state: { notice: 'created' } });
              }}
            />
          </>
        )}
      </ReferentialsGate>
    </main>
  );
}
