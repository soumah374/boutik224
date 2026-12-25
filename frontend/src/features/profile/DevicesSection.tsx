import { LogOut } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor, isNotFound } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import { RetryButton } from '../../components/ui/RetryButton';
import { formatDate } from './format';
import { useDevices, useRevokeDevice, type Device } from './devicesApi';
import { useEndSession } from './useEndSession';
import styles from './Profile.module.css';

function DeviceItem({
  device,
  pending,
  onRevoke,
}: {
  device: Device;
  pending: boolean;
  onRevoke: (device: Device) => void;
}) {
  const { t } = useTranslation();
  const name = device.name || t('profile.devices.unnamed');
  return (
    <li>
      <div className={styles.device}>
        <strong>{name}</strong>
        {device.is_current && <span className={styles.badge}>{t('profile.devices.current')}</span>}
        {device.revoked && (
          <span className={cx(styles.badge, styles.revoked)}>{t('profile.devices.revoked')}</span>
        )}
      </div>
      <span className={styles.muted}>
        {t('profile.devices.lastLogin', { date: formatDate(device.last_login_at) })}
      </span>
      {!device.revoked && (
        <Button
          variant="secondary"
          icon={LogOut}
          type="button"
          disabled={pending}
          aria-label={t('profile.devices.revoke', { name })}
          onClick={() => onRevoke(device)}
        >
          {pending ? t('profile.devices.revoking') : t('profile.devices.revoke', { name })}
        </Button>
      )}
    </li>
  );
}

export function DevicesSection() {
  const { t } = useTranslation();
  const devices = useDevices();
  const revoke = useRevokeDevice();
  const endSession = useEndSession();
  const [pendingId, setPendingId] = useState<string | null>(null);

  const onRevoke = (device: Device) => {
    setPendingId(device.id);
    revoke.mutate(device.id, {
      // Révoquer l'appareil courant, c'est se déconnecter.
      onSuccess: () => device.is_current && endSession('/connexion'),
      onSettled: () => setPendingId(null),
    });
  };

  const items = devices.data?.pages.flatMap((page) => page.results) ?? [];
  const revokeError = revoke.error
    ? isNotFound(revoke.error)
      ? t('profile.devices.gone')
      : messageFor(revoke.error)
    : undefined;

  return (
    <section className={styles.card} aria-labelledby="devices-title">
      <h2 id="devices-title">{t('profile.devices.title')}</h2>
      {devices.isPending && (
        <div role="status" aria-label={t('profile.devices.loading')} aria-busy="true">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      )}
      {devices.isError && (
        <div>
          <p role="alert">{messageFor(devices.error)}</p>
          <RetryButton
            error={devices.error}
            onRetry={() => void devices.refetch()}
            label={t('profile.devices.retry')}
          />
        </div>
      )}
      {devices.data && items.length === 0 && <p>{t('profile.devices.empty')}</p>}
      {items.length > 0 && (
        <ul aria-label={t('profile.devices.title')} className={styles.devices}>
          {items.map((device) => (
            <DeviceItem
              key={device.id}
              device={device}
              pending={pendingId === device.id}
              onRevoke={onRevoke}
            />
          ))}
        </ul>
      )}
      {revokeError && <p role="alert">{revokeError}</p>}
      {devices.hasNextPage && (
        <Button
          variant="secondary"
          type="button"
          disabled={devices.isFetchingNextPage}
          onClick={() => void devices.fetchNextPage()}
        >
          {devices.isFetchingNextPage
            ? t('profile.devices.loadingMore')
            : t('profile.devices.loadMore')}
        </Button>
      )}
    </section>
  );
}
