import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { ApiError, messageFor, needsReconnect } from '../../api/errors';
import { PageSkeleton } from '../../components/layout/AppShell';
import { Redirect } from '../../components/layout/Redirect';
import { cx } from '../../components/ui/cx';
import styles from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useProfile } from '../profile/profileApi';
import { NotProfessional } from './NotProfessional';
import { ReferentialsGate } from './ReferentialsGate';
import { ShopForm } from './ShopForm';
import { MY_SHOP_KEY, useCreateShop, useMyShop, useUpdateShop, type Shop } from './shopApi';
import { useShopDraft } from './shopDraft';
import { createPayload, emptyValues, patchPayload, type ShopFormValues } from './formModel';

/** Signale que son contenu a été affiché. */
function OnShown({ run }: { run: () => void }) {
  useEffect(run, [run]);
  return null;
}

export default function ShopCreatePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const create = useCreateShop();
  const stillOnPage = useStillOnPage();
  const queryClient = useQueryClient();
  const draft = useShopDraft();
  const [initial, setInitial] = useState(emptyValues);
  // Les référentiels sont publics : ces appels révèlent une session à renouveler, un compte qui
  // ne peut pas créer de vitrine ou une vitrine déjà là, avant que la personne remplisse.
  const mine = useMyShop();
  const update = useUpdateShop();
  const profile = useProfile();
  const online = useOnline();
  // Une fois ouvert, plus rien ne retire le formulaire (coupure, relecture) : la saisie serait
  // perdue. Le serveur tranche à l'envoi.
  const [opened, setOpened] = useState(false);
  const markOpened = useCallback(() => setOpened(true), []);

  /** Crée la vitrine ou, si ce formulaire l'a déjà créée, lui ajoute ce qui a été saisi depuis. */
  const save = async (values: ShopFormValues) => {
    // Lue à l'envoi, qui a pu attendre la création : le dernier rendu ne la connaît pas encore.
    const known = queryClient.getQueryData<Shop | null>(MY_SHOP_KEY);
    if (!known || known.id !== draft.createdId || known.status === 'closed') {
      draft.createdId = (await create.mutateAsync(createPayload(values))).id;
      return;
    }
    const body = patchPayload(initial, values);
    if (Object.keys(body).length > 0) await update.mutateAsync({ shopId: known.id, body });
  };

  if (!opened) {
    const titled = (content: ReactNode) => (
      <main className={cx(styles.page, styles.narrow)}>
        <h1>{t('shop.form.createTitle')}</h1>
        {content}
      </main>
    );
    if (profile.data && profile.data.role !== 'pro') return titled(<NotProfessional />);
    if (mine.data) {
      // Page déjà quittée, encore affichée le temps de charger la suivante : ne pas rediriger.
      if (!stillOnPage()) return <PageSkeleton />;
      return <Redirect to="/vitrine" replace state={{ notice: 'exists' }} />;
    }
    if ((mine.data === undefined || !profile.data) && !online) {
      return titled(<p role="status">{t('shop.form.offline')}</p>);
    }
    const lost = [mine, profile].find((query) => needsReconnect(query.error));
    const failed = lost ?? (!profile.data && profile.isError ? profile : undefined);
    if (failed) {
      return titled(
        <>
          <p role="alert">{messageFor(failed.error)}</p>
          <RetryButton error={failed.error} onRetry={() => void failed.refetch()} />
        </>,
      );
    }
    if (!profile.data) {
      return titled(
        <div role="status" aria-label={t('shop.form.loading')} aria-busy="true">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>,
      );
    }
  }

  return (
    <main className={cx(styles.page, styles.narrow)}>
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
                  const outdated = await draft.send(() => save(values));
                  setInitial(values);
                  if (outdated) return t('shop.form.savedExceptNew');
                } catch (error) {
                  if (error instanceof ApiError && error.code === 'shop_exists') {
                    if (stillOnPage()) {
                      navigate('/vitrine', { replace: true, state: { notice: 'exists' } });
                    }
                    return;
                  }
                  throw error;
                }
                if (stillOnPage()) {
                  navigate('/vitrine', { replace: true, state: { notice: 'created' } });
                }
              }}
            />
          </>
        )}
      </ReferentialsGate>
    </main>
  );
}
