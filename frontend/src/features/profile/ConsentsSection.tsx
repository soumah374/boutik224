import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { formatDate } from './format';
import { useConsents, useUpdateConsents } from './profileApi';
import styles from './Profile.module.css';

export function ConsentsSection() {
  const { t } = useTranslation();
  const consents = useConsents();
  const update = useUpdateConsents();

  return (
    <section className={styles.card} aria-labelledby="consents-title">
      <h2 id="consents-title">{t('profile.consents.title')}</h2>
      {consents.isPending && (
        <div role="status" aria-label={t('profile.consents.loading')} aria-busy="true">
          <div className="skeleton" />
        </div>
      )}
      {consents.isError && (
        <div>
          <p role="alert">{messageFor(consents.error)}</p>
          <RetryButton
            error={consents.error}
            onRetry={() => void consents.refetch()}
            label={t('profile.consents.retry')}
          />
        </div>
      )}
      {consents.data && (
        <div>
          <label className="switch" htmlFor="marketing">
            <input
              id="marketing"
              type="checkbox"
              role="switch"
              checked={consents.data.marketing}
              disabled={update.isPending}
              aria-describedby="marketing-hint"
              onChange={(e) => update.mutate(e.target.checked)}
            />
            {t('profile.consents.marketing')}
          </label>
          <p id="marketing-hint" className={styles.muted}>
            {t('profile.consents.hint')}
          </p>
          <p className={styles.muted}>
            {consents.data.marketing_updated_at
              ? t('profile.consents.lastChange', {
                  date: formatDate(consents.data.marketing_updated_at),
                })
              : t('profile.consents.never')}
          </p>
          {update.isError && <p role="alert">{messageFor(update.error)}</p>}
        </div>
      )}
    </section>
  );
}
