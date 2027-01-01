import { ArrowLeft } from 'lucide-react';
import { useCallback, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import styles from '../../components/ui/PhotoList.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { NoShop } from '../shop/NoShop';
import { useMyShop } from '../shop/shopApi';
import { PhotoManager } from './PhotoManager';

/** Choisir les photos qui présentent sa vitrine ; la première en est la couverture. */
export default function ShopPhotosPage() {
  const { t } = useTranslation();
  const mine = useMyShop();
  const online = useOnline();
  const title = useRef<HTMLHeadingElement>(null);
  const focusTitle = useCallback(() => title.current?.focus(), []);

  let content: ReactNode;
  if (mine.data) content = <PhotoManager shop={mine.data} focusTitle={focusTitle} />;
  else if (mine.data === null) content = <NoShop />;
  else if (mine.isError) {
    content = (
      <>
        <p role="alert">{messageFor(mine.error)}</p>
        <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />
      </>
    );
  } else if (!online) {
    // Hors ligne, la requête attend : un squelette ne finirait jamais.
    content = <p role="status">{t('common.needsNetwork')}</p>;
  } else {
    content = (
      <div role="status" aria-label={t('photos.loading')} aria-busy="true">
        <Skeleton lines={3} />
      </div>
    );
  }

  return (
    <main className={cx(panels.page, panels.narrow)}>
      <h1 ref={title} tabIndex={-1} className={styles.focusable}>
        {t('photos.title')}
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
