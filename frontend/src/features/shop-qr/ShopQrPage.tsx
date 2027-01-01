import { ArrowLeft } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { NoShop } from '../shop/NoShop';
import { useMyShop } from '../shop/shopApi';
import { QrPanel } from './QrPanel';
import styles from './ShopQr.module.css';

export default function ShopQrPage() {
  const { t } = useTranslation();
  const mine = useMyShop();
  const online = useOnline();

  let content: ReactNode;
  if (mine.data) {
    // Une vitrine fermée n'a plus de QR code : rien n'est demandé.
    content =
      mine.data.status === 'closed' ? <p>{t('qr.closed')}</p> : <QrPanel shop={mine.data} />;
  } else if (mine.data === null) content = <NoShop />;
  else if (mine.isError) {
    content = (
      <>
        <p role="alert">{messageFor(mine.error)}</p>
        <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />
      </>
    );
  } else if (!online) content = <p role="status">{t('common.needsNetwork')}</p>;
  else {
    content = (
      <div role="status" aria-label={t('qr.loading')} aria-busy="true">
        <Skeleton lines={4} />
      </div>
    );
  }

  return (
    <main className={cx(panels.page, panels.narrow)}>
      <h1>{t('qr.title')}</h1>
      {mine.data && (
        <ButtonLink variant="secondary" icon={ArrowLeft} to="/vitrine" className={styles.back}>
          {t('shop.form.back')}
        </ButtonLink>
      )}
      {content}
    </main>
  );
}
