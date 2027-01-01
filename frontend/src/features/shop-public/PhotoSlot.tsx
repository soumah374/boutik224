import { useEffect, useState, type Ref } from 'react';
import { useTranslation } from 'react-i18next';
import { PhotoMotif } from '../../components/ui/PhotoMotif';
import { useOnline } from '../../components/ui/useOnline';
import { TradeIcon } from '../home/tradeIcons';
import styles from './PublicShop.module.css';
import type { ShopPicture } from './publicShop';

interface Props {
  trade?: string | undefined;
  /** La couverture, quand la vitrine en a une. */
  cover?: { picture: ShopPicture; name: string; open: () => void; ref: Ref<HTMLButtonElement> };
}

/**
 * Place de la photo de la vitrine : la couverture, posée sur le motif et le pictogramme du métier,
 * qui tiennent la place pendant son chargement et quand elle manque. La taille ne change pas.
 */
export function PhotoSlot({ trade, cover }: Props) {
  const { t } = useTranslation();
  const online = useOnline();
  const [failed, setFailed] = useState<string>();
  // Le réseau revenu, la photo est redemandée.
  useEffect(() => {
    if (online) setFailed(undefined);
  }, [online]);
  const shown = cover && failed !== cover.picture.src ? cover : undefined;
  return (
    <div
      className={styles.photo}
      data-photo-slot={shown ? 'photo' : 'empty'}
      {...(!shown && { 'aria-hidden': true })}
    >
      <PhotoMotif />
      <span className={styles.medallion} aria-hidden="true">
        <TradeIcon code={trade ?? ''} size={30} />
      </span>
      {shown && (
        <button
          type="button"
          ref={shown.ref}
          className={styles.cover}
          aria-label={t('publicShop.enlargeCover', { name: shown.name })}
          onClick={shown.open}
        >
          <img
            src={shown.picture.src}
            srcSet={shown.picture.srcSet}
            // Sur téléphone, la miniature de 600 suffit : le réseau passe avant la finesse.
            sizes="(min-width: 900px) 424px, 50vw"
            alt={t('publicShop.cover', { name: shown.name })}
            // En tête de page : tout de suite, avant les autres images.
            {...{ fetchpriority: 'high' }}
            decoding="async"
            onError={() => setFailed(shown.picture.src)}
          />
        </button>
      )}
    </div>
  );
}
