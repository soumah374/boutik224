import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useServices } from '../../app/ServicesContext';
import ImageUploader from '../media/ImageUploader';
import { removeShopPhoto } from './photoAttachment';

const MAX_PHOTOS = 10;
const QUERY_KEY = ['shops', 'mine'];

function useMyShop() {
  const { api } = useServices();
  return useQuery({
    queryKey: QUERY_KEY,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/shops/mine/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}

/** Messages propres à ce parcours ; le reste passe par le module d'erreurs commun. */
const PHOTO_MESSAGES: Record<string, string> = {
  shop_incomplete: 'photos.errors.lastPhoto',
  photo_limit: 'photos.errors.limit',
  not_owner: 'photos.errors.notOwner',
};

export default function ShopPhotosPage() {
  const { t } = useTranslation();
  const { api } = useServices();
  const queryClient = useQueryClient();
  const shop = useMyShop();
  const [confirming, setConfirming] = useState<number | null>(null);
  const [uploaded, setUploaded] = useState(false);

  const remove = useMutation({
    mutationFn: (photoId: number) => removeShopPhoto(api, shop.data!.id, photoId),
    onSettled: () => setConfirming(null),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: QUERY_KEY }),
  });

  if (shop.isPending) {
    return (
      <main>
        <div role="status" aria-label={t('photos.loading')} aria-busy="true">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      </main>
    );
  }
  if (shop.isError) {
    const missing = shop.error instanceof ApiError && shop.error.status === 404;
    return (
      <main>
        {missing ? (
          <p>{t('photos.noShop')}</p>
        ) : (
          <>
            <p role="alert">{messageFor(shop.error)}</p>
            <RetryButton error={shop.error} onRetry={() => void shop.refetch()} />
          </>
        )}
      </main>
    );
  }

  const { photos } = shop.data;
  const removeError = remove.error;
  const removeKey = removeError instanceof ApiError ? PHOTO_MESSAGES[removeError.code] : undefined;

  return (
    <main>
      <h1>{t('photos.title')}</h1>
      <p>{t('photos.count', { count: photos.length, max: MAX_PHOTOS })}</p>

      {removeError && <p role="alert">{removeKey ? t(removeKey) : messageFor(removeError)}</p>}

      <ul className="photo-list">
        {photos.map((photo, index) => (
          <li key={photo.id}>
            <span>{t('photos.item', { n: index + 1 })}</span>
            {confirming === photo.id ? (
              <div role="group" aria-label={t('photos.confirm')}>
                <p>{t('photos.confirm')}</p>
                <button
                  type="button"
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(photo.id)}
                >
                  {t('photos.confirmYes')}
                </button>
                <button type="button" onClick={() => setConfirming(null)}>
                  {t('photos.confirmNo')}
                </button>
              </div>
            ) : (
              <button
                type="button"
                aria-label={t('photos.remove', { n: index + 1 })}
                onClick={() => {
                  remove.reset();
                  setConfirming(photo.id);
                }}
              >
                {t('photos.removeShort')}
              </button>
            )}
          </li>
        ))}
      </ul>

      {photos.length >= MAX_PHOTOS ? (
        <p>{t('photos.limitReached', { max: MAX_PHOTOS })}</p>
      ) : (
        <>
          <ImageUploader onReady={() => setUploaded(true)} />
          {uploaded && <p role="note">{t('photos.attachUnavailable')}</p>}
        </>
      )}
    </main>
  );
}
