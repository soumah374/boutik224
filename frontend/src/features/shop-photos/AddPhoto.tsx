import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import panels from '../../components/ui/Panels.module.css';
import styles from '../../components/ui/PhotoList.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import ImageUploader from '../media/ImageUploader';
import type { Media } from '../media/mediaApi';
import { isAddClosed, isPhotoSpent, MAX_PHOTOS, photoMessage, type usePhotos } from './usePhotos';

interface Props {
  attach: ReturnType<typeof usePhotos>['attach'];
  /** On ne sait pas si la dernière écriture est passée : aucun envoi. */
  unsure: boolean;
  /** Identifiants des médias déjà dans la vitrine. */
  keys: string[];
  /** Vrai à 10 photos. */
  full: boolean;
  onAdded: () => void;
  /** Échec dont le message doit survivre à ce formulaire. */
  onLost: (message: string) => void;
}

/** Une photo à la fois : envoyée, elle est rattachée à la vitrine sans autre geste. */
export function AddPhoto({ attach, unsure, keys, full, onAdded, onLost }: Props) {
  const { t } = useTranslation();
  /** Photo envoyée qui n'est pas encore rattachée. */
  const [pending, setPending] = useState<string>();
  // Change pour repartir d'un envoi neuf.
  const [round, setRound] = useState(0);
  const title = useRef<HTMLHeadingElement>(null);

  const restart = () => {
    setPending(undefined);
    setRound((n) => n + 1);
    title.current?.focus();
  };

  const send = (mediaId: string) =>
    attach.mutate(mediaId, {
      onSuccess: () => {
        restart();
        onAdded();
      },
      onError: (error) => {
        if (isAddClosed(error)) onLost(photoMessage(error, t));
        else if (isPhotoSpent(error)) restart();
      },
    });

  // Relue après un doute, la vitrine porte la photo : elle est ajoutée.
  const arrived = !unsure && pending !== undefined && attach.isError && keys.includes(pending);
  useEffect(() => {
    if (!arrived) return;
    attach.reset();
    restart();
    onAdded();
    // À la seule arrivée de la photo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [arrived]);

  // Stable : l'envoi rejouerait son effet, focus compris, à chaque nouvelle fonction.
  const latest = useRef(send);
  latest.current = send;
  const onReady = useCallback((media: Media) => {
    setPending(media.id);
    latest.current(media.id);
  }, []);

  return (
    <section className={panels.card} aria-labelledby="photo-add">
      <h2 id="photo-add" ref={title} tabIndex={-1} className={styles.focusable}>
        {t('photos.add')}
      </h2>
      {full && <p>{t('photos.limitReached', { max: MAX_PHOTOS })}</p>}
      <p role="status">{attach.isPending ? t('photos.attaching') : ''}</p>
      {!unsure && attach.error && <p role="alert">{photoMessage(attach.error, t)}</p>}
      {/* La photo envoyée est gardée : la rattacher de nouveau ne la renvoie pas. */}
      {!unsure && pending && attach.error && (
        <RetryButton
          error={attach.error}
          onRetry={() => send(pending)}
          label={t('photos.retryAttach')}
        />
      )}
      {(!full || pending) && (
        <fieldset className={styles.uploader} disabled={attach.isPending || unsure} hidden={unsure}>
          <ImageUploader
            key={round}
            onStart={() => {
              setPending(undefined);
              attach.reset();
            }}
            onReady={onReady}
            onReset={() => {
              setPending(undefined);
              attach.reset();
            }}
          />
        </fieldset>
      )}
    </section>
  );
}
