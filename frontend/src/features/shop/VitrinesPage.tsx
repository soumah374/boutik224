import { House, LogIn, Plus, Store } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Redirect } from '../../components/layout/Redirect';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import { PanelMessage } from '../../components/ui/PanelMessage';
import styles from '../../components/ui/Panels.module.css';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useSession } from '../auth/useSession';
import { useProfile } from '../profile/profileApi';
import { useMyShop } from './shopApi';

/** Au-delà, la page s'affiche sans attendre le rôle. */
const ROLE_WAIT_MS = 4000;

/**
 * Destination publique de « Vitrine » hors démonstration : sans recherche (BE-030), on ne liste
 * rien ; on dit comment ouvrir une vitrine, et où gérer la sienne. Le professionnel connecté va
 * droit à la sienne ; tant que son rôle est inconnu, un lien l'y mène.
 */
export default function VitrinesPage() {
  const { t } = useTranslation();
  const { isAuthenticated } = useSession();
  const profile = useProfile({ enabled: isAuthenticated });
  const role = profile.data?.role;
  const owner = Boolean(useMyShop({ enabled: false }).data);
  const stillOnPage = useStillOnPage();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), ROLE_WAIT_MS);
    return () => clearTimeout(timer);
  }, []);
  useDocumentTitle(t('vitrines.title'));
  const toOwnShop = isAuthenticated && role === 'pro';
  // Rôle connu après le départ, la page encore affichée : ne pas rediriger.
  if (toOwnShop && stillOnPage()) return <Redirect to="/vitrine" replace />;
  // Lecture en cours seulement : hors ligne ou en échec, la page s'affiche.
  if (toOwnShop || (isAuthenticated && profile.isLoading && !slow)) {
    return (
      <main className={cx(styles.page, styles.narrow)}>
        <div role="status" aria-label={t('common.loading')} className="skeleton" />
      </main>
    );
  }
  return (
    <main className={cx(styles.page, styles.narrow)}>
      <div className={styles.column}>
        <PanelMessage icon={Store} title={t('vitrines.title')}>
          <p>{t('vitrines.how')}</p>
          {isAuthenticated && (role === undefined || (role === 'client' && owner)) && (
            <ButtonLink icon={Store} to="/vitrine" replace>
              {t('profile.myShop')}
            </ButtonLink>
          )}
        </PanelMessage>
        {(!isAuthenticated || (role === 'client' && !owner)) && (
          <section className={styles.card} aria-labelledby="vitrines-present">
            <h2 id="vitrines-present">{t('vitrines.present')}</h2>
            <ButtonLink
              variant={isAuthenticated ? 'primary' : 'secondary'}
              icon={Plus}
              to="/vitrine/nouvelle"
            >
              {t('shop.present.title')}
            </ButtonLink>
          </section>
        )}
        {!isAuthenticated && (
          <section className={styles.card} aria-labelledby="vitrines-mine">
            <h2 id="vitrines-mine">{t('vitrines.mine')}</h2>
            <ButtonLink icon={LogIn} to="/connexion" state={{ from: '/vitrine' }}>
              {t('vitrines.signIn')}
            </ButtonLink>
          </section>
        )}
        <ButtonLink variant="quiet" icon={House} to="/">
          {t('soon.home')}
        </ButtonLink>
      </div>
    </main>
  );
}
