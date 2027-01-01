import { CircleHelp, LayoutDashboard, LogOut, Store, UserRound } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { LegalLinks } from '../../components/layout/LegalLinks';
import { Button } from '../../components/ui/Button';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useLogout } from '../auth/authApi';
import { ProfileShop } from './ProfileShop';
import { AppearanceSection } from './AppearanceSection';
import { ConsentsSection } from './ConsentsSection';
import { DeleteAccountSection } from './DeleteAccountSection';
import { DevicesSection } from './DevicesSection';
import styles from './Profile.module.css';
import { ProfileForm } from './ProfileForm';
import { useProfile } from './profileApi';

export default function ProfilePage() {
  const { t } = useTranslation();
  const profile = useProfile();
  const logout = useLogout();
  const online = useOnline();
  const pro = profile.data?.role === 'pro';

  const logoutButton = (
    <Button
      variant="secondary"
      icon={LogOut}
      disabled={logout.isPending}
      onClick={() => logout.mutate()}
    >
      {logout.isPending ? t('profile.loggingOut') : t('profile.logout')}
    </Button>
  );

  const helpLink = (
    <ButtonLink variant="secondary" icon={CircleHelp} to="/aide">
      {t('help.link')}
    </ButtonLink>
  );

  // Hors ligne sans données, les requêtes attendent : des squelettes ne finiraient jamais.
  if (!profile.data && !online) {
    return (
      <main className={styles.page}>
        <p role="status">{t('common.needsNetwork')}</p>
        <AppearanceSection />
        <div className={styles.account}>
          {helpLink}
          {logoutButton}
          <LegalLinks />
        </div>
      </main>
    );
  }

  return (
    <main className={styles.page}>
      {profile.isPending && (
        <div role="status" aria-label={t('profile.loading')} aria-busy="true">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      )}
      {profile.isError && (
        <div className={styles.state}>
          <p role="alert">{messageFor(profile.error)}</p>
          <RetryButton error={profile.error} onRetry={() => void profile.refetch()} />
        </div>
      )}
      {profile.data && (
        <section className={styles.header}>
          <span className={styles.avatar}>
            {pro ? <Store size={36} /> : <UserRound size={36} />}
          </span>
          <div className={styles.identity}>
            <h1>{profile.data.full_name || t('profile.noName')}</h1>
            <dl>
              <div>
                <dt>{t('profile.phone')}</dt>
                <dd>{profile.data.phone_masked}</dd>
              </div>
              <div>
                <dt>{t('profile.role')}</dt>
                <dd>
                  {t(`profile.roles.${profile.data.role}`, { defaultValue: profile.data.role })}
                </dd>
              </div>
            </dl>
          </div>
        </section>
      )}
      <div className={styles.layout}>
        <div className={styles.column}>
          {profile.data && <ProfileForm profile={profile.data} />}
          {profile.data && <ProfileShop role={profile.data.role} />}
          {profile.data?.role === 'admin' && (
            <section className={styles.card} aria-labelledby="profile-admin-title">
              <h2 id="profile-admin-title">{t('profile.admin.title')}</h2>
              <p className={styles.muted}>{t('profile.admin.text')}</p>
              <ButtonLink variant="secondary" icon={LayoutDashboard} to="/administration">
                {t('profile.admin.open')}
              </ButtonLink>
            </section>
          )}
          <ConsentsSection />
        </div>
        <div className={styles.column}>
          <DevicesSection />
          <AppearanceSection />
        </div>
      </div>
      <div className={styles.account}>
        {helpLink}
        {logoutButton}
        <DeleteAccountSection />
        <LegalLinks />
      </div>
    </main>
  );
}
