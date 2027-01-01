import { ArrowDown, ArrowUp, Trash2 } from 'lucide-react';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { Photo } from '../../components/ui/Photo';
import styles from '../../components/ui/PhotoList.module.css';
import type { Direction } from '../../lib/useReorder';
import { parseRealizations } from '../shop-public/useRealizations';
import type { ShopPhoto } from './usePhotos';

interface Props {
  photo: ShopPhoto;
  index: number;
  count: number;
  /** Vitrine fermée : seul le retrait reste permis. */
  closed: boolean;
  /** Un nouvel ordre s'enregistre : rien ne bouge avant la réponse. */
  frozen: boolean;
  /** Pourquoi cette photo ne peut pas être retirée, le cas échéant. */
  kept: string | undefined;
  onMove: (id: number, direction: Direction) => void;
  onRemove: (id: number) => void;
}

export function PhotoItem({
  photo,
  index,
  count,
  closed,
  frozen,
  kept,
  onMove,
  onRemove,
}: Props) {
  const { t } = useTranslation();
  const keptId = useId();
  const n = index + 1;
  // Même lecture prudente des adresses que pour les réalisations.
  const [image] = parseRealizations([photo]);

  const move = (direction: Direction, Icon: typeof ArrowUp, disabled: boolean) => (
    <Button
      variant="secondary"
      icon={Icon}
      disabled={disabled || frozen}
      data-move={`${photo.id}-${direction}`}
      aria-label={t(`photos.${direction}Of`, { n })}
      onClick={() => onMove(photo.id, direction)}
    >
      {t(`photos.${direction}`)}
    </Button>
  );

  return (
    <li className={cx(panels.card, styles.item)}>
      <div className={styles.photo}>
        <Photo
          {...(image && {
            image: { src: image.src, srcSet: image.srcSet, alt: t('photos.item', { n }) },
          })}
          sizes="120px"
        />
      </div>
      <div className={styles.body}>
        {index === 0 && <p className={styles.cover}>{t('photos.cover')}</p>}
        <div className={panels.actions}>
          {!closed && count > 1 && (
            <>
              {move('up', ArrowUp, index === 0)}
              {move('down', ArrowDown, index === count - 1)}
            </>
          )}
          <Button
            variant="danger"
            icon={Trash2}
            disabled={kept !== undefined}
            aria-label={t('photos.removeOf', { n })}
            aria-describedby={kept && keptId}
            onClick={() => onRemove(photo.id)}
          >
            {t('photos.remove')}
          </Button>
        </div>
        {kept && <p id={keptId}>{kept}</p>}
      </div>
    </li>
  );
}
