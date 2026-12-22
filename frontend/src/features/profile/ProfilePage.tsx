import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { messageFor } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { useLogout } from '../auth/authApi';

function useProfile() {
  const { api } = useServices();
  return useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/me/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}

export default function ProfilePage() {
  const { t } = useTranslation();
  const profile = useProfile();
  const logout = useLogout();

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
          <button type="button" onClick={() => void profile.refetch()}>
            {t('common.retry')}
          </button>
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
      {profile.data?.role === 'pro' && (
        <Link className="button" to="/vitrine">
          {t('profile.myShop')}
        </Link>
      )}
      <button type="button" disabled={logout.isPending} onClick={() => logout.mutate()}>
        {logout.isPending ? t('profile.loggingOut') : t('profile.logout')}
      </button>
    </main>
  );
}
