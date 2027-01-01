import { Download, LogIn, Printer, RefreshCw, Upload } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor, needsReconnect } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { DoubtNotice } from '../../components/ui/DoubtNotice';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { QrCode } from '../../components/ui/QrCode';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { useDoubt, useDoubtLifted } from '../../lib/useDoubt';
import { MY_SHOP_KEY, type Shop } from '../shop/shopApi';
import { PrintSheet } from './PrintSheet';
import styles from './ShopQr.module.css';
import { fileName, qrKey, useQr } from './useQr';

/** Ce que scanner le code fait aujourd'hui, selon l'état de la vitrine. */
const REACH: Record<string, string | undefined> = {
  registered: 'qr.notYet',
  phone_verified: 'qr.notYet',
  suspended: 'qr.suspended',
};

export function QrPanel({ shop }: { shop: Shop }) {
  const { t } = useTranslation();
  const online = useOnline();
  const { links, rotate, download } = useQr(shop.id);
  const [confirming, setConfirming] = useState(false);
  const [done, setDone] = useState('');
  const doubt = useDoubt(qrKey(shop.id));
  const shopDoubt = useDoubt(MY_SHOP_KEY);
  const queryClient = useQueryClient();
  /** Version à renouveler lors de la dernière demande. */
  const asked = useRef<number>();
  const feedback = useRef<HTMLParagraphElement>(null);
  const [toRead, setToRead] = useState(false);
  useDoubtLifted(doubt.about, () => {
    const read = queryClient.getQueryData<{ version: number }>(qrKey(shop.id));
    const before = asked.current;
    let said = 'doubt.done';
    if (before !== undefined && read) {
      said = read.version > before ? 'qr.renewed' : 'qr.unchanged';
    }
    download.reset();
    setDone(t(said));
    setToRead(true);
  });
  // Le résultat reçoit le focus dès que sa place est à l'écran.
  useEffect(() => {
    if (!toRead || !feedback.current) return;
    feedback.current.focus();
    setToRead(false);
  }, [toRead, links.data]);
  // Renouvellement arrivé après coup : le message suit le code à l'écran.
  const shown = links.data?.version;
  useEffect(() => {
    if (shown === undefined || asked.current === undefined || shown <= asked.current) return;
    setDone((said) => (said === t('qr.unchanged') ? t('qr.renewed') : said));
  }, [shown, t]);
  // La fenêtre ne reste pas ouverte sur un code dont on ne sait plus rien.
  useEffect(() => {
    if (doubt.about) setConfirming(false);
  }, [doubt.about]);

  const name = shop.name ?? t('publicShop.unnamed');
  const status = shop.status ?? 'registered';
  const reach = shopDoubt.about ? undefined : REACH[status];
  const message = (error: unknown) =>
    error instanceof ApiError && error.code === 'invalid_transition'
      ? t('qr.closed')
      : messageFor(error);

  // Ni montré, ni imprimable, ni renouvelable : l'ancien code est peut-être mort.
  if (doubt.about) return <DoubtNotice doubt={doubt} takeFocus={rotate.isError} />;

  if (!links.data) {
    if (links.isError) {
      return (
        <>
          <p role="alert">{message(links.error)}</p>
          <RetryButton error={links.error} onRetry={() => void links.refetch()} />
        </>
      );
    }
    if (!online) return <p role="status">{t('common.needsNetwork')}</p>;
    return (
      <div role="status" aria-label={t('qr.loading')} aria-busy="true">
        <Skeleton lines={4} />
      </div>
    );
  }

  const { qr_url: value, version } = links.data;
  const signedOut = needsReconnect(rotate.error);
  const renew = () => {
    asked.current = version;
    rotate.mutate(version, {
      onSuccess: () => {
        setConfirming(false);
        download.reset();
        setDone(t('qr.renewed'));
      },
    });
  };

  return (
    <div className={panels.column}>
      <p>{t('qr.use')}</p>
      {reach && <p>{t(reach)}</p>}
      {shopDoubt.about && <DoubtNotice doubt={shopDoubt} />}
      {!shopDoubt.about && (status === 'registered' || status === 'phone_verified') && (
        <ButtonLink icon={Upload} to="/vitrine" className={styles.start}>
          {t('qr.publish')}
        </ButtonLink>
      )}
      <div className={cx(panels.card, styles.code)}>
        <p className={styles.name}>{name}</p>
        <QrCode value={value} label={t('qr.label')} />
      </div>
      <p ref={feedback} role="status" tabIndex={-1} className={styles.feedback}>
        {done}
      </p>
      {download.error && <p role="alert">{message(download.error)}</p>}
      <div className={panels.actions}>
        <Button
          icon={needsReconnect(download.error) ? LogIn : Download}
          loading={download.isPending}
          onClick={() => {
            setDone('');
            download.mutate(fileName(name), { onSuccess: () => setDone(t('qr.downloaded')) });
          }}
        >
          {t(needsReconnect(download.error) ? 'common.reconnect' : 'qr.download')}
        </Button>
        <Button variant="secondary" icon={Printer} onClick={() => window.print()}>
          {t('qr.print')}
        </Button>
      </div>
      <div className={panels.card}>
        <p>{t('qr.renewWhy')}</p>
        <Button
          variant="secondary"
          icon={RefreshCw}
          onClick={() => {
            rotate.reset();
            setDone('');
            setConfirming(true);
          }}
        >
          {t('qr.renew')}
        </Button>
      </div>
      <PrintSheet name={name} value={value} />
      <ConfirmDialog
        open={confirming}
        title={t('qr.confirm.title')}
        description={t('qr.confirm.text')}
        confirmLabel={t(signedOut ? 'common.reconnect' : 'qr.confirm.yes')}
        confirmIcon={signedOut ? LogIn : RefreshCw}
        danger
        loading={rotate.isPending}
        {...(rotate.error && { error: message(rotate.error) })}
        onConfirm={renew}
        onCancel={() => setConfirming(false)}
      />
    </div>
  );
}
