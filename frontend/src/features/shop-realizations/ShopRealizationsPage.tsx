import { ArrowLeft } from 'lucide-react';
import { useCallback, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { useRealizations } from '../shop-public/useRealizations';
import { NoShop } from '../shop/NoShop';
import { NotProNotice, useNotPro } from '../shop/NotProNotice';
import { useMyShop, type Shop } from '../shop/shopApi';
import { GalleryManager } from './GalleryManager';
import styles from '../../components/ui/PhotoList.module.css';

function Failure({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <>
      <p role="alert">{messageFor(error)}</p>
      <RetryButton error={error} onRetry={onRetry} />
    </>
  );
}

function Waiting() {
  const { t } = useTranslation();
  const online = useOnline();
  // Hors ligne, la demande attend : un squelette ne finirait jamais.
  if (!online) return <p role="status">{t('common.needsNetwork')}</p>;
  return <Skeleton lines={3} label={t('publicShop.realizationsLoading')} />;
}

function Gallery({ shop, focusTitle }: { shop: Shop; focusTitle: () => void }) {
  const { data, error, isError, refetch } = useRealizations(shop.id, true);
  const notPro = useNotPro();
  if (data) {
    return (
      <GalleryManager
        {...(notPro && {
          addRefused: <NotProNotice status={shop.status} hasPhoto={shop.photos.length > 0} />,
        })}
        shopId={shop.id}
        items={data}
        closed={shop.status === 'closed'}
        focusTitle={focusTitle}
      />
    );
  }
  if (isError) return <Failure error={error} onRetry={() => void refetch()} />;
  return <Waiting />;
}

/** Ajouter, légender, ordonner et retirer les réalisations de sa vitrine. */
export default function ShopRealizationsPage() {
  const { t } = useTranslation();
  const mine = useMyShop();
  const title = useRef<HTMLHeadingElement>(null);
  const focusTitle = useCallback(() => title.current?.focus(), []);

  let content: ReactNode;
  if (mine.data) content = <Gallery shop={mine.data} focusTitle={focusTitle} />;
  else if (mine.data === null) content = <NoShop />;
  else if (mine.isError) {
    content = <Failure error={mine.error} onRetry={() => void mine.refetch()} />;
  } else content = <Waiting />;

  return (
    <main className={cx(panels.page, panels.narrow)}>
      <h1 ref={title} tabIndex={-1} className={styles.focusable}>
        {t('realizations.title')}
      </h1>
      {mine.data && (
        <ButtonLink variant="secondary" icon={ArrowLeft} to="/vitrine" className={styles.back}>
          {t('shop.form.back')}
        </ButtonLink>
      )}
      {content}
    </main>
  );
}
