import { ArrowRight, CircleHelp, LogOut, RefreshCw } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { messageFor } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { LEGAL } from '../../config/legal';
import { PageSkeleton } from '../../components/layout/AppShell';
import { LegalLinks } from '../../components/layout/LegalLinks';
import { Redirect } from '../../components/layout/Redirect';
import { Button } from '../../components/ui/Button';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useLoginDestination, useLogout } from '../auth/authApi';
import { useAnchor } from '../help/useAnchor';
import { DeleteAccountSection } from '../profile/DeleteAccountSection';
import { useProfile } from '../profile/profileApi';
import { ConsentForm } from './ConsentForm';
import styles from './Legal.module.css';
import './legalTexts';
import { canShow, isNewer } from './legalState';
import { postponeKey } from './postpone';
import { updateApp } from './updateApp';

/**
 * Le texte demandé ne peut pas être montré : rien à accepter. `ahead` : l'application est en
 * avance sur le serveur, la mettre à jour n'y changerait rien. Dans les deux cas, on peut passer.
 */
function Unshown({ ahead, onLater }: { ahead: boolean; onLater: () => void }) {
  const { t } = useTranslation();
  const [updating, setUpdating] = useState(false);
  return (
    <div className={styles.unshown}>
      <p role="status">{t(ahead ? 'consent.ahead.text' : 'consent.update.text')}</p>
      {!ahead && (
        <>
          <Button
            icon={RefreshCw}
            disabled={updating}
            onClick={() => {
              setUpdating(true);
              void updateApp().finally(() => setUpdating(false));
            }}
          >
            {t(updating ? 'consent.update.updating' : 'consent.update.action')}
          </Button>
          <p>{t('consent.update.still')}</p>
        </>
      )}
      <Button variant="secondary" icon={ArrowRight} onClick={onLater}>
        {t('consent.later')}
      </Button>
      <ButtonLink variant="secondary" icon={CircleHelp} to="/aide">
        {t('help.link')}
      </ButtonLink>
    </div>
  );
}

/**
 * Demande d'accord (BE-075 § 6). Sans accepter, on peut lire les textes, se déconnecter ou
 * supprimer son compte.
 */
export default function ConsentPage() {
  const { t } = useTranslation();
  const page = useRef<HTMLElement>(null);
  const profile = useProfile();
  const online = useOnline();
  const logout = useLogout();
  const destination = useLoginDestination();
  const stillOnPage = useStillOnPage();
  const legal = profile.data?.legal;
  const pending = legal?.published ? legal.pending : [];
  const unshown = pending.filter(({ document, version }) => !canShow(document, version));
  const ahead = unshown.every(({ document, version }) =>
    isNewer(LEGAL.documents[document].version, version),
  );
  const title = t(
    unshown.length === 0 ? 'consent.title' : ahead ? 'consent.ahead.title' : 'consent.update.title',
  );
  const { consentPostponed } = useServices();
  const navigate = useNavigate();
  useDocumentTitle(title);
  useAnchor(page);

  if (profile.data && pending.length === 0) {
    return stillOnPage() ? <Redirect to={destination} replace /> : <PageSkeleton />;
  }

  const content = () => {
    if (profile.data) {
      const later = () => {
        consentPostponed.key = postponeKey(profile.data);
        navigate(destination, { replace: true });
      };
      return unshown.length > 0 ? (
        <>
          <Unshown ahead={ahead} onLater={later} />
          <LegalLinks />
        </>
      ) : (
        <ConsentForm pending={pending} />
      );
    }
    if (!online) return <p role="status">{t('consent.offline')}</p>;
    if (!profile.isError) return <PageSkeleton />;
    return (
      <>
        <p role="alert">{messageFor(profile.error)}</p>
        <RetryButton error={profile.error} onRetry={() => void profile.refetch()} />
      </>
    );
  };

  return (
    <main ref={page} className={styles.page}>
      <h1 tabIndex={-1}>{title}</h1>
      {content()}
      <section className={styles.leave} aria-labelledby="consent-leave">
        <h2 id="consent-leave">{t('consent.leave.title')}</h2>
        <p>{t('consent.leave.text')}</p>
        <Button
          variant="secondary"
          icon={LogOut}
          disabled={logout.isPending}
          onClick={() => logout.mutate()}
        >
          {t(logout.isPending ? 'profile.loggingOut' : 'profile.logout')}
        </Button>
        <DeleteAccountSection />
      </section>
    </main>
  );
}
