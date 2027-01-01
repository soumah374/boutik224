import { CircleHelp, LogOut, RefreshCw } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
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
import { canShow } from './legalState';
import { updateApp } from './updateApp';

/** Le texte demandé n'est pas dans cette version : rien à accepter, une mise à jour. */
function Update() {
  const { t } = useTranslation();
  const [updating, setUpdating] = useState(false);
  return (
    <>
      <p role="status">{t('consent.update.text')}</p>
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
      <ButtonLink variant="secondary" icon={CircleHelp} to="/aide">
        {t('help.link')}
      </ButtonLink>
    </>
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
  const outdated = pending.some(({ document, version }) => !canShow(document, version));
  const title = t(outdated ? 'consent.update.title' : 'consent.title');
  useDocumentTitle(title);
  useAnchor(page);

  if (profile.data && pending.length === 0) {
    return stillOnPage() ? <Redirect to={destination} replace /> : <PageSkeleton />;
  }

  const content = () => {
    if (profile.data)
      return outdated ? (
        <>
          <Update />
          <LegalLinks />
        </>
      ) : (
        <ConsentForm pending={pending} />
      );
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
