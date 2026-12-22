import { http, HttpResponse } from 'msw';
import { ApiError } from '../../api/errors';
import { createServices } from '../../app/services';
import { memoryStorage } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import { readyMedia } from '../media/mediaMocks';
import {
  AttachmentUnsupportedError,
  attachMediaToShop,
  attachPhotoByKey,
  removeShopPhoto,
} from './photoAttachment';

const api = () => createServices({ baseUrl: API, storage: memoryStorage() }).api;

describe('rattachement des photos (contrat actuel : `key`)', () => {
  it('POST /shops/{id}/photos/ avec la clé fournie', async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/shops/7/photos/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ id: 3, key: 'shops/7/facade.jpg' }, { status: 201 });
      }),
    );
    expect(await attachPhotoByKey(api(), 7, 'shops/7/facade.jpg')).toEqual({
      id: 3,
      key: 'shops/7/facade.jpg',
    });
    expect(body).toEqual({ key: 'shops/7/facade.jpg' });
  });

  it('remonte photo_limit (400) comme erreur de l’API', async () => {
    server.use(
      http.post(`${API}/api/v1/shops/7/photos/`, () =>
        HttpResponse.json(apiError('photo_limit', 'Nombre maximal de photos atteint.'), {
          status: 400,
        }),
      ),
    );
    await expect(attachPhotoByKey(api(), 7, 'shops/7/a.jpg')).rejects.toMatchObject({
      code: 'photo_limit',
      status: 400,
    });
  });

  it('un média envoyé ne peut pas être rattaché : aucune clé `shops/<id>/…` n’existe pour lui', async () => {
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
