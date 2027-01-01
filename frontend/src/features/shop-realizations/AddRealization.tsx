import { Plus } from 'lucide-react';
import { useCallback, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { TextField } from '../../components/ui/TextField';
import ImageUploader from '../media/ImageUploader';
import type { Media } from '../media/mediaApi';
import { captionError, MAX_CAPTION } from './caption';
import styles from '../../components/ui/PhotoList.module.css';
import { galleryMessage, isPhotoSpent, isShopClosed, type Gallery } from './useGallery';

interface Props {
  add: Gallery['add'];
  /** Vrai à 30 réalisations. */
  full: boolean;
  max: number;
  onAdded: () => void;
  /** Échec dont le message doit survivre à ce formulaire. */
  onLost: (message: string) => void;
}

/** Une photo à la fois : l'envoyer, la légender, l'ajouter. */
export function AddRealization({ add, full, max, onAdded, onLost }: Props) {
  const { t } = useTranslation();
  const [media, setMedia] = useState<Media | null>(null);
  const [caption, setCaption] = useState('');
  const [invalid, setInvalid] = useState<string>();
  // Change pour repartir d'un envoi neuf.
  const [round, setRound] = useState(0);
  const title = useRef<HTMLHeadingElement>(null);
  const field = useRef<HTMLInputElement>(null);

  const { reset } = add;
  // Stable : l'envoi rejouerait son effet, focus compris, à chaque nouvelle fonction.
  const onReady = useCallback(
    (ready: Media) => {
      reset();
      setMedia(ready);
    },
    [reset],
  );

  /** Repart d'un envoi neuf. La légende est gardée quand la photo est à remplacer. */
  const restart = (keepCaption: boolean) => {
    setMedia(null);
    if (!keepCaption) setCaption('');
    setInvalid(undefined);
    setRound((n) => n + 1);
    title.current?.focus();
  };

  const send = () => {
    if (!media || add.isPending) return;
    const problem = captionError(caption, t);
    setInvalid(problem);
    if (problem) {
      field.current?.focus();
      return;
    }
    add.mutate(
      { media_id: media.id, caption: caption.trim() },
      {
        onSuccess: () => {
          restart(false);
          onAdded();
        },
        onError: (error) => {
          if (isShopClosed(error)) onLost(galleryMessage(error, t));
          else if (isPhotoSpent(error)) restart(true);
        },
      },
    );
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    send();
  };

  return (
    <section className={panels.card} aria-labelledby="realization-add">
      <h2 id="realization-add" ref={title} tabIndex={-1} className={styles.focusable}>
        {t('realizations.add.title')}
      </h2>
      {full && <p>{t('realizations.add.full', { max })}</p>}
      {add.error && <p role="alert">{galleryMessage(add.error, t)}</p>}
      {/* Relancer la demande ferme la session et mène à la connexion, sans renvoyer le jeton. */}
      {needsReconnect(add.error) && <RetryButton error={add.error} onRetry={send} />}
      {/* Une photo déjà prête reste visible : elle pourra être ajoutée dès qu'une place se libère. */}
      {(!full || media) && (
        <>
          <fieldset className={styles.uploader} disabled={add.isPending}>
            <ImageUploader
              key={round}
              onReady={onReady}
              onReset={() => {
                setMedia(null);
                add.reset();
              }}
            />
          </fieldset>
          {media && (
            <form className={cx(panels.column, styles.form)} noValidate onSubmit={submit}>
              <TextField
                ref={field}
                label={t('realizations.caption.label')}
                hint={t('realizations.caption.hint', { max: MAX_CAPTION })}
                error={invalid}
                announce={false}
                readOnly={add.isPending}
                value={caption}
                onChange={(event) => setCaption(event.target.value)}
              />
              <Button type="submit" icon={Plus} loading={add.isPending}>
                {t('realizations.add.submit')}
              </Button>
            </form>
          )}
        </>
      )}
    </section>
  );
}
