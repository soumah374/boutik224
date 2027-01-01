import { useCallback, useEffect, useId, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router-dom';
import { Photo } from '../../components/ui/Photo';
import { PhotoSlot } from './PhotoSlot';
import { PhotoViewer } from './PhotoViewer';
import type { ShopPicture } from './publicShop';
import styles from './ShopPhotos.module.css';

interface Props {
  photos: ShopPicture[];
  /** Nombre de photos annoncé par la copie, tant que la réponse n'est pas là. */
  awaited: number;
  name: string;
  trade?: string | undefined;
  /** La fiche place la couverture en tête et les autres photos après elle. */
  children: (cover: ReactNode, others: ReactNode) => ReactNode;
}

/**
 * La vue en grand tient dans l'historique : le retour du téléphone la ferme sans quitter la
 * vitrine.
 */
function useViewer() {
  const { pathname, search, hash, state } = useLocation();
  const navigate = useNavigate();
  const shown = (state as { photo?: number } | null)?.photo;
  // Le retour n'est pas immédiat : deux appuis sur « Fermer » ne reculent qu'une fois.
  const closing = useRef(false);
  useEffect(() => {
    if (shown === undefined) closing.current = false;
  }, [shown]);
  const show = useCallback(
    (photo: number, replace: boolean) =>
      void navigate(
        { pathname, search, hash },
        { replace, state: { ...(state as object | null), photo } },
      ),
    [navigate, pathname, search, hash, state],
  );
  const open = (photo: number) => show(photo, false);
  const move = useCallback((photo: number) => show(photo, true), [show]);
  const close = () => {
    if (closing.current) return;
    closing.current = true;
    void navigate(-1);
  };
  return { shown, open, move, close };
}

export function ShopPhotos({ photos, awaited, name, trade, children }: Props) {
  const { t } = useTranslation();
  const heading = useId();
  const viewer = useViewer();
  const coverButton = useRef<HTMLButtonElement>(null);
  const [first, ...rest] = photos;

  const cover = (
    <PhotoSlot
      trade={trade}
      {...(first && {
        cover: { picture: first, name, ref: coverButton, open: () => viewer.open(0) },
      })}
    />
  );
  const empty = Math.max(0, awaited - 1);
  const others = (rest.length > 0 || empty > 0) && (
    <section className={styles.section} aria-labelledby={heading}>
      <h2 id={heading}>{t('publicShop.photos')}</h2>
      <ul className={styles.thumbnails}>
        {rest.map(({ id, src, urls }, i) => (
          <li key={id}>
            <button
              type="button"
              aria-label={t('publicShop.enlarge', { n: i + 2, count: photos.length })}
              onClick={() => viewer.open(i + 1)}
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
        {Array.from({ length: empty }, (_, i) => (
          <li key={`empty-${i}`} className={styles.awaited} aria-hidden="true" />
        ))}
      </ul>
    </section>
  );
  return (
    <>
      {children(cover, others)}
      <PhotoViewer
        photos={photos}
        index={viewer.shown}
        name={name}
        onMove={viewer.move}
        onClose={viewer.close}
      />
    </>
  );
}
