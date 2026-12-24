import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useLogout } from '../auth/authApi';
import { AppearanceSection } from './AppearanceSection';
import { ConsentsSection } from './ConsentsSection';
import { DeleteAccountSection } from './DeleteAccountSection';
import { DevicesSection } from './DevicesSection';
import { ProfileForm } from './ProfileForm';
import { useProfile } from './profileApi';

export default function ProfilePage() {
  const { t } = useTranslation();
  const profile = useProfile();
  const logout = useLogout();
  const online = useOnline();

  // Hors ligne sans données, les requêtes attendent : des squelettes ne finiraient jamais.
  if (!profile.data && !online) {
    return (
      <main>
        <p role="status">{t('common.needsNetwork')}</p>
        <AppearanceSection />
      </main>
    );
  }

  return (
    <main>
      {profile.isPending && (
        <div role="status" aria-label={t('profile.loading')} aria-busy="true">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      )}
      {profile.isError && (
        <div>
          <p role="alert">{messageFor(profile.error)}</p>
          <RetryButton error={profile.error} onRetry={() => void profile.refetch()} />
        </div>
      )}
      {profile.data && (
        <section>
          <h1>{profile.data.full_name || t('profile.noName')}</h1>
          <dl>
            <dt>{t('profile.phone')}</dt>
            <dd>{profile.data.phone_masked}</dd>
            <dt>{t('profile.role')}</dt>
            <dd>{t(`profile.roles.${profile.data.role}`, { defaultValue: profile.data.role })}</dd>
          </dl>
        </section>
      )}
      {profile.data && <ProfileForm profile={profile.data} />}
      <ConsentsSection />
      <DevicesSection />
      <AppearanceSection />
      {profile.data?.role === 'pro' && (
        <Link className="button" to="/vitrine">
          {t('profile.myShop')}
        </Link>
      )}
      <button type="button" disabled={logout.isPending} onClick={() => logout.mutate()}>
        {logout.isPending ? t('profile.loggingOut') : t('profile.logout')}
      </button>
      <DeleteAccountSection />
    </main>
  );
}
