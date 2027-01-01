import { LogIn, Save, Trash2, Undo2 } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useFocusOnceClosed } from '../../components/ui/useModal';
import { useReorder, type Direction } from '../../lib/useReorder';
import { MAX_REALIZATIONS, type Realization } from '../shop-public/useRealizations';
import { AddRealization } from './AddRealization';
import { RealizationItem } from './RealizationItem';
import styles from '../../components/ui/PhotoList.module.css';
import { galleryMessage, useGallery } from './useGallery';

interface Props {
  shopId: number;
  items: Realization[];
  closed: boolean;
  /** Ce qui remplace l'ajout quand le compte n'envoie plus de photos. */
  addRefused?: ReactNode;
  /** Reprend le focus quand l'élément qui l'avait a disparu. */
  focusTitle: () => void;
}

export function GalleryManager({ shopId, items, closed, addRefused, focusTitle }: Props) {
  const { t } = useTranslation();
  const { add, rename, reorder, remove } = useGallery(shopId);
  const [notice, setNotice] = useState({ text: '', round: 0 });
  const [lost, setLost] = useState('');
  const [removing, setRemoving] = useState<number | null>(null);
  const focusAfterRemoval = useFocusOnceClosed(removing !== null, focusTitle);
  const { shown, dirty, list, move, clear } = useReorder(items, closed);

  /** Annonce la réussite ; un texte identique au précédent est annoncé lui aussi. */
  const announce = (text: string) => {
    setLost('');
    setNotice(({ round }) => ({ text, round: round + 1 }));
  };
  /** Garde le message d'un formulaire qui disparaît, et reprend son focus. */
  const reportLost = (message: string) => {
    announce('');
    setLost(message);
    focusTitle();
  };

  const moveTo = (id: number, direction: Direction) => {
    reorder.reset();
    announce(t('realizations.moved', move(id, direction)));
  };

  const saveOrder = () =>
    reorder.mutate(
      shown.map(({ id }) => id),
      {
        onSuccess: () => {
          clear();
          announce(t('realizations.order.saved'));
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
        announce(t('realizations.removed'));
      },
    });
  };

  const signedOut = needsReconnect(remove.error);

  return (
    <div className={panels.column}>
      {/* Toujours en place : un lecteur d'écran n'annonce que ce qui change dans une zone connue. */}
      <p role="status" className={styles.notice}>
        <span key={notice.round}>{notice.text}</span>
      </p>
      {lost && <p role="alert">{lost}</p>}
      {closed ? (
        <p className={panels.muted}>{t('realizations.closed')}</p>
      ) : (
        (addRefused ?? (
          <AddRealization
            add={add}
            full={items.length >= MAX_REALIZATIONS}
            max={MAX_REALIZATIONS}
            onAdded={() => announce(t('realizations.added'))}
            onLost={reportLost}
          />
        ))
      )}
      <p className={styles.count}>
        {items.length === 0
          ? t(closed ? 'realizations.none' : 'realizations.empty')
          : t('realizations.count', { count: items.length, max: MAX_REALIZATIONS })}
      </p>
      {(dirty || reorder.error) && (
        <div className={cx(panels.card, styles.order)}>
          {dirty && <p>{t('realizations.order.unsaved')}</p>}
          {reorder.error && <p role="alert">{galleryMessage(reorder.error, t)}</p>}
          {needsReconnect(reorder.error) && (
            <RetryButton error={reorder.error} onRetry={saveOrder} />
          )}
          {dirty && (
            <div className={panels.actions}>
              <Button icon={Save} loading={reorder.isPending} onClick={saveOrder}>
                {t('realizations.order.save')}
              </Button>
              <Button
                variant="secondary"
                icon={Undo2}
                disabled={reorder.isPending}
                onClick={() => {
                  clear();
                  reorder.reset();
                  announce(t('realizations.order.cancelled'));
                  focusTitle();
                }}
              >
                {t('realizations.order.cancel')}
              </Button>
            </div>
          )}
        </div>
      )}
      {items.length > 0 && (
        <ul ref={list} className={styles.list} aria-label={t('realizations.list')}>
          {shown.map((item, index) => (
            <RealizationItem
              key={item.id}
              item={item}
              index={index}
              count={shown.length}
              closed={closed}
              frozen={reorder.isPending}
              rename={rename}
              onLost={reportLost}
              onRenamed={() => announce(t('realizations.caption.saved'))}
              onMove={moveTo}
              onRemove={(id) => {
                remove.reset();
                setRemoving(id);
              }}
            />
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={removing !== null}
        title={t('realizations.confirm.title')}
        description={t('realizations.confirm.text')}
        confirmLabel={t(signedOut ? 'common.reconnect' : 'realizations.remove')}
        confirmIcon={signedOut ? LogIn : Trash2}
        danger
        loading={remove.isPending}
        {...(remove.error && { error: galleryMessage(remove.error, t) })}
        onConfirm={confirmRemoval}
        onCancel={() => setRemoving(null)}
      />
    </div>
  );
}
