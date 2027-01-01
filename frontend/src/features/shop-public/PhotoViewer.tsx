import { ChevronLeft, ChevronRight, X } from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import overlay from '../../components/ui/Overlay.module.css';
import { useModal } from '../../components/ui/useModal';
import type { ShopPicture } from './publicShop';
import styles from './ShopPhotos.module.css';

interface Props {
  photos: ShopPicture[];
  /** Photo montrée ; `undefined` : fenêtre fermée. */
  index: number | undefined;
  name: string;
  onMove: (index: number) => void;
  onClose: () => void;
}

/** Les photos de présentation en grand, une à la fois. */
export function PhotoViewer({ photos, index, name, onMove, onClose }: Props) {
  const { t } = useTranslation();
  const id = useId();
  const open = index !== undefined && photos[index] !== undefined;
  const ref = useModal(open, onClose);
  const [failed, setFailed] = useState<string>();

  useEffect(() => {
    if (index === undefined) return;
    const onKeyDown = (event: KeyboardEvent) => {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (step && photos[index + step]) onMove(index + step);
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [index, photos, onMove]);

  if (!open) return null;
  const picture = photos[index]!;
  const src = picture.urls['1200'] ?? picture.src;
  const position = { n: index + 1, count: photos.length };
  const arrow = (step: 1 | -1, icon: typeof X, label: string) => (
    <Button
      variant="secondary"
      icon={icon}
      // `aria-disabled` et non `disabled` : au bout, le focus reste sur la flèche.
      aria-disabled={!photos[index + step]}
      onClick={() => photos[index + step] && onMove(index + step)}
    >
      {label}
    </Button>
  );
  return createPortal(
    <div className={overlay.dialogLayer}>
      <div className={overlay.scrim} aria-hidden="true" onClick={onClose} />
      <div
        ref={ref}
        className={styles.viewer}
        role="dialog"
        aria-modal="true"
        aria-labelledby={id}
        tabIndex={-1}
      >
        <div className={cx(overlay.header, styles.header)}>
          <h2 id={id} className={overlay.title} aria-live="polite">
            {t('publicShop.photoPosition', position)}
          </h2>
          <Button variant="quiet" icon={X} onClick={onClose} data-autofocus>
            {t('publicShop.close')}
          </Button>
        </div>
        {failed === src ? (
          <p className={styles.unreadable}>{t('publicShop.photoFailed')}</p>
        ) : (
          <img
            key={src}
            className={styles.large}
            src={src}
            alt={t('publicShop.photoLarge', { name, ...position })}
            decoding="async"
            onError={() => setFailed(src)}
          />
        )}
        {photos.length > 1 && (
          <div className={cx(overlay.actions, styles.arrows)}>
            {arrow(-1, ChevronLeft, t('publicShop.previousPhoto'))}
            {arrow(1, ChevronRight, t('publicShop.nextPhoto'))}
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}
