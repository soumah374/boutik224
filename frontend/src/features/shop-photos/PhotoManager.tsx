import { ArrowRight, LogIn, Save, Trash2, Undo2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import styles from '../../components/ui/PhotoList.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useFocusOnceClosed } from '../../components/ui/useModal';
import { useReorder, type Direction } from '../../lib/useReorder';
import { useNotPro } from '../shop/NotProNotice';
import type { Shop } from '../shop/shopApi';
import { AddPhoto } from './AddPhoto';
import { PhotoItem } from './PhotoItem';
import { MAX_PHOTOS, photoMessage, usePhotos } from './usePhotos';

interface Props {
  shop: Shop;
  /** Reprend le focus quand l'élément qui l'avait a disparu. */
  focusTitle: () => void;
}

export function PhotoManager({ shop, focusTitle }: Props) {
  const { t } = useTranslation();
  const { attach, reorder, remove } = usePhotos(shop.id);
  const notPro = useNotPro();
  const [notice, setNotice] = useState({ text: '', round: 0 });
  const [lost, setLost] = useState('');
  const [removing, setRemoving] = useState<number | null>(null);
  const focusAfterRemoval = useFocusOnceClosed(removing !== null, focusTitle);

  const status = shop.status ?? 'registered';
  const closed = status === 'closed';
  const online = status === 'active';
  const { photos } = shop;
  const { shown, dirty, list, move, clear } = useReorder(photos, closed);

  /** Annonce la réussite ; un texte identique au précédent est annoncé lui aussi. */
  const announce = (text: string) => {
    setLost('');
    setNotice(({ round }) => ({ text, round: round + 1 }));
  };
  const reportLost = (message: string) => {
    announce('');
    setLost(message);
    focusTitle();
  };
  const moveTo = (id: number, direction: Direction) => {
    reorder.reset();
    announce(t('photos.moved', move(id, direction)));
  };
  const saveOrder = () =>
    reorder.mutate(
      shown.map(({ id }) => id),
      {
        onSuccess: () => {
          clear();
          announce(t('photos.order.saved'));
          focusTitle();
        },
      },
    );
  const confirmRemoval = () => {
    if (removing === null) return;
    remove.mutate(removing, {
      onSuccess: () => {
        focusAfterRemoval();
        setRemoving(null);
        announce(t('photos.removed'));
      },
    });
  };

  // Une vitrine en ligne garde au moins une photo : dit avant que le serveur ne refuse.
  const kept =
    online && photos.length === 1
      ? t(notPro ? 'photos.lastOnlineNoAdd' : 'photos.lastOnline')
      : undefined;
  const signedOut = needsReconnect(remove.error);
  const notYetOnline = status === 'registered' || status === 'phone_verified';

  return (
    <div className={panels.column}>
      <p className={panels.muted}>{t('photos.intro')}</p>
      {/* Toujours en place : un lecteur d'écran n'annonce que ce qui change dans une zone connue. */}
      <p role="status" className={styles.notice}>
        <span key={notice.round}>{notice.text}</span>
      </p>
      {lost && <p role="alert">{lost}</p>}
      {closed && <p>{t('photos.closed')}</p>}
      {!closed && notPro && <p>{t('photos.notPro')}</p>}
      {!closed && !notPro && (
        <AddPhoto
          attach={attach}
          full={photos.length >= MAX_PHOTOS}
          onAdded={() => announce(t('photos.added'))}
          onLost={reportLost}
        />
      )}
      <p className={styles.count}>
        {photos.length === 0
          ? t('photos.empty')
          : t('photos.count', { count: photos.length, max: MAX_PHOTOS })}
      </p>
      {(dirty || reorder.error) && (
        <div className={cx(panels.card, styles.order)}>
          {dirty && <p>{t('photos.order.unsaved')}</p>}
          {reorder.error && <p role="alert">{photoMessage(reorder.error, t)}</p>}
          {needsReconnect(reorder.error) && (
            <RetryButton error={reorder.error} onRetry={saveOrder} />
          )}
          {dirty && (
            <div className={panels.actions}>
              <Button icon={Save} loading={reorder.isPending} onClick={saveOrder}>
                {t('photos.order.save')}
              </Button>
              <Button
                variant="secondary"
                icon={Undo2}
                disabled={reorder.isPending}
                onClick={() => {
                  clear();
                  reorder.reset();
                  announce(t('photos.order.cancelled'));
                  focusTitle();
                }}
              >
                {t('photos.order.cancel')}
              </Button>
            </div>
          )}
        </div>
      )}
      {photos.length > 0 && (
        <ul ref={list} className={styles.list} aria-label={t('photos.list')}>
          {shown.map((photo, index) => (
            <PhotoItem
              key={photo.id}
              photo={photo}
              index={index}
              count={shown.length}
              closed={closed}
              frozen={reorder.isPending}
              kept={kept}
              onMove={moveTo}
              onRemove={(id) => {
                remove.reset();
                setRemoving(id);
              }}
            />
          ))}
        </ul>
      )}
      {notYetOnline && photos.length > 0 && (
        <ButtonLink icon={ArrowRight} to="/vitrine" className={styles.next}>
          {t('photos.next')}
        </ButtonLink>
      )}
      <ConfirmDialog
        open={removing !== null}
        title={t('photos.confirm.title')}
        description={t('photos.confirm.text')}
        confirmLabel={t(signedOut ? 'common.reconnect' : 'photos.remove')}
        confirmIcon={signedOut ? LogIn : Trash2}
        danger
        loading={remove.isPending}
        {...(remove.error && { error: photoMessage(remove.error, t) })}
        onConfirm={confirmRemoval}
        onCancel={() => setRemoving(null)}
      />
    </div>
  );
}
