import { Save, Trash2, Undo2 } from 'lucide-react';
import { useLayoutEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { MAX_REALIZATIONS, type Realization } from '../shop-public/useRealizations';
import { AddRealization } from './AddRealization';
import { RealizationItem, type Direction } from './RealizationItem';
import styles from './ShopRealizations.module.css';
import { galleryMessage, useGallery } from './useGallery';

interface Props {
  shopId: number;
  items: Realization[];
  closed: boolean;
  /** Reprend le focus quand l'élément qui l'avait a disparu. */
  focusTitle: () => void;
}

/** L'ordre choisi, appliqué à la liste du moment : ajouts à la fin, retraits ignorés. */
function arrange(items: Realization[], order: number[] | null): Realization[] {
  if (!order) return items;
  const chosen = order.flatMap((id) => items.find((item) => item.id === id) ?? []);
  return [...chosen, ...items.filter(({ id }) => !order.includes(id))];
}

export function GalleryManager({ shopId, items, closed, focusTitle }: Props) {
  const { t } = useTranslation();
  const { add, rename, reorder, remove } = useGallery(shopId);
  const [order, setOrder] = useState<number[] | null>(null);
  const [notice, setNotice] = useState('');
  const [removing, setRemoving] = useState<number | null>(null);
  const moved = useRef<{ id: number; direction: Direction } | null>(null);
  const list = useRef<HTMLUListElement>(null);

  const shown = closed ? items : arrange(items, order);
  const dirty = shown.some((item, index) => item.id !== items[index]?.id);

  // La photo déplacée emporte le focus ; arrivée au bout, il passe à l'autre bouton.
  useLayoutEffect(() => {
    if (!moved.current) return;
    const { id, direction } = moved.current;
    moved.current = null;
    const find = (to: Direction) =>
      list.current?.querySelector<HTMLButtonElement>(`[data-move="${id}-${to}"]`);
    const same = find(direction);
    (same?.disabled ? find(direction === 'up' ? 'down' : 'up') : same)?.focus();
  }, [order]);

  const move = (id: number, direction: Direction) => {
    const ids = shown.map((item) => item.id);
    const from = ids.indexOf(id);
    const to = from + (direction === 'up' ? -1 : 1);
    ids.splice(to, 0, ...ids.splice(from, 1));
    moved.current = { id, direction };
    reorder.reset();
    setOrder(ids);
    setNotice(t('realizations.moved', { n: to + 1, count: ids.length }));
  };

  const saveOrder = () =>
    reorder.mutate(
      shown.map(({ id }) => id),
      {
        onSuccess: (_data, sent) => {
          // Un déplacement fait pendant l'envoi reste à enregistrer.
          setOrder((current) => (current?.join() === sent.join() ? null : current));
          setNotice(t('realizations.order.saved'));
          focusTitle();
        },
      },
    );

  const confirmRemoval = () => {
    if (removing === null) return;
    remove.mutate(removing, {
      onSuccess: () => {
        setRemoving(null);
        setNotice(t('realizations.removed'));
        // Après la fermeture de la fenêtre, qui rend le focus à un bouton disparu.
        setTimeout(focusTitle, 0);
      },
    });
  };

  return (
    <div className={panels.column}>
      {/* Toujours en place : un lecteur d'écran n'annonce que ce qui change dans une zone connue. */}
      <p role="status" className={styles.notice}>
        {notice}
      </p>
      {closed ? (
        <p className={panels.muted}>{t('realizations.closed')}</p>
      ) : (
        <AddRealization
          add={add}
          full={items.length >= MAX_REALIZATIONS}
          max={MAX_REALIZATIONS}
          onAdded={() => setNotice(t('realizations.added'))}
        />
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
            <RetryButton error={reorder.error} onRetry={reorder.reset} />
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
                  setOrder(null);
                  reorder.reset();
                  setNotice(t('realizations.order.cancelled'));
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
              rename={rename}
              onRenamed={() => setNotice(t('realizations.caption.saved'))}
              onMove={move}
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
        confirmLabel={t('realizations.remove')}
        confirmIcon={Trash2}
        danger
        loading={remove.isPending}
        {...(remove.error && { error: galleryMessage(remove.error, t) })}
        onConfirm={confirmRemoval}
        onCancel={() => setRemoving(null)}
      />
    </div>
  );
}
