import { useId, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Photo } from '../../components/ui/Photo';
import { PhotoSlot } from './PhotoSlot';
import { PhotoViewer } from './PhotoViewer';
import type { ShopPicture } from './publicShop';
import styles from './ShopPhotos.module.css';

interface Props {
  photos: ShopPicture[];
  name: string;
  trade?: string | undefined;
  /** La fiche place la couverture en tête et les autres photos après elle. */
  children: (cover: ReactNode, others: ReactNode) => ReactNode;
}

export function ShopPhotos({ photos, name, trade, children }: Props) {
  const { t } = useTranslation();
  const heading = useId();
  const [shown, setShown] = useState<number>();
  const coverButton = useRef<HTMLButtonElement>(null);
  const [first, ...rest] = photos;

  const cover = (
    <PhotoSlot
      trade={trade}
      {...(first && {
        cover: { picture: first, name, ref: coverButton, open: () => setShown(0) },
      })}
    />
  );
  const others = rest.length > 0 && (
    <section className={styles.section} aria-labelledby={heading}>
      <h2 id={heading}>{t('publicShop.photos')}</h2>
      <ul className={styles.thumbnails}>
        {rest.map(({ id, src, urls }, i) => (
          <li key={id}>
            <button
              type="button"
              aria-label={t('publicShop.enlarge', { n: i + 2, count: photos.length })}
              onClick={() => setShown(i + 1)}
            >
              <Photo
                image={{
                  src: urls['200'] ?? src,
                  ...(urls['200'] &&
                    urls['600'] && { srcSet: `${urls['200']} 200w, ${urls['600']} 600w` }),
                  alt: '',
                }}
                sizes="(min-width: 900px) 180px, 90px"
              />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
  return (
    <>
      {children(cover, others)}
      <PhotoViewer
        photos={photos}
        index={shown}
        name={name}
        onMove={setShown}
        onClose={() => setShown(undefined)}
      />
    </>
  );
}
