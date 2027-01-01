import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { ApiError, messageFor, needsReconnect, waitText } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { PageSkeleton } from '../../components/layout/AppShell';
import { Redirect } from '../../components/layout/Redirect';
import { cx } from '../../components/ui/cx';
import styles from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { usePublicProfileConsent } from '../legal/legalApi';
import { canShow } from '../legal/legalState';
import { PROFILE_KEY, useProfile, type Profile } from '../profile/profileApi';
import { CannotCreate } from './CannotCreate';
import { PresentActivity } from './PresentActivity';
import { roleRefusal, serverRefusal, type Refusal } from './refusal';
import { ReferentialsGate } from './ReferentialsGate';
import { ShopForm } from './ShopForm';
import {
  fetchMyShop,
  MY_SHOP_KEY,
  reloadProfile,
  useCreateShop,
  useMyShop,
  useUpdateShop,
  type Shop,
} from './shopApi';
import { useShopDraft } from './shopDraft';
import { createPayload, emptyValues, patchPayload, type ShopFormValues } from './formModel';

/** Signale que son contenu a été affiché. */
function OnShown({ run }: { run: () => void }) {
  useEffect(run, [run]);
  return null;
}

/** La demande a pu être traitée : réponse perdue, illisible ou erreur du serveur. */
const mayHaveSucceeded = (error: unknown) =>
  !(error instanceof ApiError) ||
  (!error.reconnect && !error.resumable && (error.status === 0 || error.status >= 500));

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
  const { api } = useServices();
  const role = profile.data?.role;
  // Une fois ouvert, plus rien ne retire le formulaire (coupure, relecture) : la saisie serait
  // perdue. Le serveur tranche à l'envoi.
  const [openedAs, setOpenedAs] = useState<string>();
  const opened = openedAs !== undefined;
  // Le rôle à l'ouverture : il passe à `pro` à la création, sans changer l'écran en cours.
  const markOpened = useCallback(() => setOpenedAs((first) => first ?? role), [role]);
  const presenting = (openedAs ?? role) === 'client';
  const [refusal, setRefusal] = useState<Refusal>();
  const consent = usePublicProfileConsent(presenting);

  /** Refus lié au texte de la case : ce qu'il faut faire, selon la version relue. */
  const errorText = (error: unknown) => {
    if (!(error instanceof ApiError)) return messageFor(error);
    if (error.code === 'rate_limited') {
      return t('shop.form.rateLimited', { wait: waitText(error.retryAfter) });
    }
    if (error.code === 'legal_not_published') return t('legal.shopNotPublished');
    if (error.code !== 'legal_version_outdated') return messageFor(error);
    const online = consent.online();
    const missing = online !== null && !canShow('publicProfile', online);
    return t(missing ? 'legal.shopUpdate' : 'legal.shopChanged');
  };

  /**
   * Réponse perdue : la vitrine existe-t-elle ? Sinon, ou sans réponse, l'erreur d'origine reste.
   * `wasAbsent` faux : on ignore si elle vient de cet envoi.
   */
  const recover = async (error: unknown, wasAbsent: boolean): Promise<Shop> => {
    const found = await fetchMyShop(api).catch(() => null);
    if (!found) {
      // La vitrine a pu être créée : le rôle en mémoire ne vaut plus. Sans attendre la relecture.
      void reloadProfile(queryClient);
      throw error;
    }
    queryClient.setQueryData(MY_SHOP_KEY, found);
    await reloadProfile(queryClient);
    if (!wasAbsent) throw new ApiError({ status: 409, code: 'shop_exists', message: '' });
    return found;
  };

  /** Crée la vitrine ou, si ce formulaire l'a déjà créée, lui ajoute ce qui a été saisi depuis. */
  const save = async (values: ShopFormValues) => {
    // Lue à l'envoi, qui a pu attendre la création : le dernier rendu ne la connaît pas encore.
    const known = queryClient.getQueryData<Shop | null>(MY_SHOP_KEY);
    if (!known || known.id !== draft.createdId || known.status === 'closed') {
      const version = consent.version();
      try {
        const body = {
          ...createPayload(values),
          ...(version && { public_profile_consent_version: version }),
        };
        draft.createdId = (await create.mutateAsync(body)).id;
      } catch (error) {
        if (error instanceof ApiError && error.code.startsWith('legal_')) await consent.reload();
        if (!mayHaveSucceeded(error)) throw error;
        draft.createdId = (await recover(error, known === null)).id;
      }
      return;
    }
    const body = patchPayload(initial, values);
    if (Object.keys(body).length > 0) await update.mutateAsync({ shopId: known.id, body });
  };

  const title =
    presenting || roleRefusal(role) ? t('shop.present.title') : t('shop.form.createTitle');
  const titled = (content: ReactNode) => (
    <main className={cx(styles.page, styles.narrow)}>
      <h1>{title}</h1>
      {content}
    </main>
  );
  const loading = (
    <div role="status" aria-label={t('shop.form.loading')} aria-busy="true">
      <div className="skeleton" />
      <div className="skeleton" />
    </div>
  );

  if (refusal) return titled(<CannotCreate reason={refusal} answered />);
  if (!opened) {
    if (mine.data) {
      // Page déjà quittée, encore affichée le temps de charger la suivante : ne pas rediriger.
      if (!stillOnPage()) return <PageSkeleton />;
      return <Redirect to="/vitrine" replace state={{ notice: 'exists' }} />;
    }
    const known = roleRefusal(role);
    if (known) return titled(mine.isPending ? loading : <CannotCreate reason={known} />);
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
    if (!profile.data) return titled(loading);
  }

  return titled(
    <>
      {presenting && (
        <div className={styles.state}>
          <PresentActivity />
        </div>
      )}
      <ReferentialsGate extraPending={!opened && mine.isPending}>
        {({ communes, trades }) => (
          <>
            <OnShown run={markOpened} />
            <ShopForm
              initial={initial}
              communes={communes}
              trades={trades}
              askConsent={presenting}
              errorMessage={errorText}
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
                  const refused = serverRefusal(error);
                  if (refused) return setRefusal(refused);
                  throw error;
                }
                if (stillOnPage()) {
                  // Dit seulement si le profil le confirme (201, ou relecture réussie).
                  const now = queryClient.getQueryData<Profile>(PROFILE_KEY)?.role;
                  const notice = presenting && now === 'pro' ? 'becamePro' : 'created';
                  navigate('/vitrine', { replace: true, state: { notice } });
                }
              }}
            />
          </>
        )}
      </ReferentialsGate>
    </>,
  );
}
