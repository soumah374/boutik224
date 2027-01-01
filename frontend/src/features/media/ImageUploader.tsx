import { useEffect, useRef, type ChangeEvent } from 'react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { useImageUpload, type ImageUploadOptions, type UploadState } from './useImageUpload';
import type { Media } from './mediaApi';
import { ACCEPT_ATTRIBUTE } from './validateImage';

interface Props {
  onReady?: (media: Media) => void;
  /** Un fichier est choisi : ce qui concernait le précédent n'a plus lieu. */
  onStart?: () => void;
  /** La photo prête est abandonnée pour une autre. */
  onReset?: () => void;
  /** Réglages (délais, compression, envoi) : surtout utiles aux tests. */
  options?: ImageUploadOptions;
}

export function mediaSrcSet(media: Media): { src: string; srcSet: string } | null {
  const sizes = ['200', '600'].filter((w) => media.variants[w]);
  const first = sizes[0];
  if (!first) return null;
  return {
    src: media.variants[first] ?? '',
    srcSet: sizes.map((w) => `${media.variants[w]} ${w}w`).join(', '),
  };
}

function statusText(state: UploadState, t: TFunction): string {
  if (state.phase === 'ready') return t('media.status.ready');
  if (state.phase !== 'running') return '';
  if (state.step === 'upload' && state.progress !== null && state.progress > 0) {
    return t('media.status.uploadingPercent', { percent: state.progress });
  }
  return t(`media.status.${state.step}`);
}

export default function ImageUploader({ onReady, onStart, onReset, options }: Props) {
  const { t } = useTranslation();
  const { state, start, retry, cancel, reset } = useImageUpload(options);
  const alertRef = useRef<HTMLDivElement>(null);
  const notified = useRef<string | null>(null);

  useEffect(() => {
    // Après la fermeture du sélecteur de fichier, le navigateur rend le focus au champ : on attend.
    const focusTimer =
      state.phase === 'error' ? setTimeout(() => alertRef.current?.focus(), 0) : undefined;
    if (state.phase === 'ready' && notified.current !== state.media.id) {
      notified.current = state.media.id;
      onReady?.(state.media);
    }
    return () => clearTimeout(focusTimer);
  }, [state, onReady]);

  const onPick = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    onStart?.();
    start(file);
  };

  const picker = state.phase === 'idle' || (state.phase === 'error' && !state.failure.retryable);
  const image = state.phase === 'ready' ? mediaSrcSet(state.media) : null;

  return (
    <section aria-label={t('media.title')} className="uploader">
      {picker && (
        <div className="uploader-pickers">
          <label className="file-button">
            {t('media.choose')}
            <input type="file" className="sr-only" accept={ACCEPT_ATTRIBUTE} onChange={onPick} />
          </label>
          <label className="file-button">
            {t('media.capture')}
            <input
              type="file"
              className="sr-only"
              accept={ACCEPT_ATTRIBUTE}
              capture="environment"
              onChange={onPick}
            />
          </label>
        </div>
      )}

      <div role="status" aria-live="polite" className="uploader-status">
        {statusText(state, t)}
      </div>

      {state.phase === 'running' && state.step === 'upload' && (
        <div
          role="progressbar"
          aria-label={t('media.progressLabel')}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={state.progress ?? 0}
          className="progress"
        >
          <div className="progress-bar" style={{ width: `${state.progress ?? 0}%` }} />
        </div>
      )}
      {state.phase === 'running' && (
        <button type="button" onClick={cancel}>
          {t('media.cancel')}
        </button>
      )}

      {state.phase === 'error' && (
        <div>
          <div role="alert" tabIndex={-1} ref={alertRef}>
            {state.failure.message}
          </div>
          {state.failure.retryable ? (
            <button type="button" onClick={retry}>
              {t(state.failure.reconnect ? 'common.reconnect' : 'common.retry')}
            </button>
          ) : (
            <button type="button" onClick={reset}>
              {t('media.another')}
            </button>
          )}
        </div>
      )}

      {state.phase === 'ready' && (
        <div>
          {image && (
            <img
              {...image}
              sizes="(max-width: 480px) 200px, 600px"
              alt={t('media.alt')}
              loading="lazy"
              width={state.media.width ?? undefined}
              height={state.media.height ?? undefined}
              className="uploaded-photo"
            />
          )}
          <button
            type="button"
            onClick={() => {
              reset();
              onReset?.();
            }}
          >
            {t('media.change')}
          </button>
        </div>
      )}
    </section>
  );
}
