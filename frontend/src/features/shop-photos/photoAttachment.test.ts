import { http, HttpResponse } from 'msw';
import { ApiError } from '../../api/errors';
import { createServices } from '../../app/services';
import { memoryStorage } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import { readyMedia } from '../media/mediaMocks';
import { AttachmentUnsupportedError, attachMediaToShop, removeShopPhoto } from './photoAttachment';

const api = () => createServices({ baseUrl: API, storage: memoryStorage() }).api;

describe('rattachement des photos', () => {
  it('un média envoyé n’est pas encore rattaché : l’écran est à faire (FE-049)', async () => {
    // Aucun handler : toute requête échouerait (onUnhandledRequest: 'error').
    const call = attachMediaToShop(api(), 7, { ...readyMedia } as never);
    await expect(call).rejects.toBeInstanceOf(AttachmentUnsupportedError);
  });

  it('DELETE /shops/{id}/photos/{photo}/ : 204', async () => {
    server.use(
      http.delete(`${API}/api/v1/shops/7/photos/3/`, () => new HttpResponse(null, { status: 204 })),
    );
    await expect(removeShopPhoto(api(), 7, 3)).resolves.toBeUndefined();
  });

  it('DELETE : 422 shop_incomplete sur la dernière photo d’une vitrine active', async () => {
    server.use(
      http.delete(`${API}/api/v1/shops/7/photos/3/`, () =>
        HttpResponse.json(apiError('shop_incomplete', 'Vitrine incomplète.'), { status: 422 }),
      ),
    );
    const error = await removeShopPhoto(api(), 7, 3).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: 'shop_incomplete' });
  });
});
