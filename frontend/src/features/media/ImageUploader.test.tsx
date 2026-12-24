import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderWithServices } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import ImageUploader from './ImageUploader';
import type { UploadOptions } from './uploadToStorage';
import {
  MEDIA_ID,
  STORAGE_URL,
  allMediaHandlers,
  readyMedia,
  uploadUrlResponse,
  uploadedMedia,
} from './mediaMocks';
import { fakeClocks } from '../../test/clocks';

const TIMING = { completeRetryDelaysMs: [1, 1], pollDelaysMs: [1, 1, 2], pollTimeoutMs: 400 };
const photo = (size = 2000, type = 'image/jpeg', name = 'photo.jpg') =>
  new File([new Uint8Array(size)], name, { type });
const identity = async (f: File) => f;

function setup(props: Partial<React.ComponentProps<typeof ImageUploader>> = {}) {
  const onReady = vi.fn();
  const view = renderWithServices(
    <ImageUploader
      onReady={onReady}
      options={{ timing: TIMING, compress: identity, ...props.options }}
    />,
  );
  return { ...view, onReady, user: userEvent.setup({ applyAccept: false }) };
}
const pick = (user: ReturnType<typeof userEvent.setup>, file: File) =>
  user.upload(screen.getByLabelText('Choisir une photo'), file);

describe('ImageUploader', () => {
  beforeEach(() => server.use(...allMediaHandlers()));

  it('envoie la photo en 4 étapes puis affiche la miniature avec srcset', async () => {
    const calls: string[] = [];
    let uploadBody: unknown;
    let storageForm: FormData | undefined;
    let storageAuth: string | null = 'unset';
    let polls = 0;
    server.use(
      http.post(`${API}/api/v1/media/upload-url/`, async ({ request }) => {
        calls.push('upload-url');
        uploadBody = await request.json();
        return HttpResponse.json(uploadUrlResponse, { status: 201 });
      }),
      http.post(STORAGE_URL, async ({ request }) => {
        calls.push('storage');
        storageAuth = request.headers.get('Authorization');
        storageForm = await request.formData();
        return new HttpResponse(null, { status: 204 });
      }),
      http.post(`${API}/api/v1/media/${MEDIA_ID}/complete/`, () => {
        calls.push('complete');
        return HttpResponse.json(uploadedMedia);
      }),
      http.get(`${API}/api/v1/media/${MEDIA_ID}/`, () => {
        calls.push('detail');
        return HttpResponse.json(++polls < 3 ? uploadedMedia : readyMedia);
      }),
    );
    const { user, onReady, container } = setup();
    await pick(user, photo(2000));

    const img = await screen.findByRole('img', { name: 'Photo envoyée' });
    expect(img).toHaveAttribute('srcset', expect.stringContaining('/200.webp 200w'));
    expect(img).toHaveAttribute('srcset', expect.stringContaining('/600.webp 600w'));
    expect(img).toHaveAttribute('loading', 'lazy');
    expect(img).toHaveAttribute('src', expect.stringContaining('/200.webp'));
    expect(calls.slice(0, 3)).toEqual(['upload-url', 'storage', 'complete']);
    expect(calls.filter((c) => c === 'detail')).toHaveLength(3);
    expect(uploadBody).toEqual({ content_type: 'image/jpeg', size: 2000 });
    expect(storageAuth).toBeNull();
    expect([...storageForm!.keys()]).toEqual(['key', 'Content-Type', 'file']);
    expect(onReady).toHaveBeenCalledWith(
      expect.objectContaining({ id: MEDIA_ID, status: 'ready' }),
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it('propose aussi la prise de vue directe (capture)', () => {
    setup();
    const camera = screen.getByLabelText('Prendre une photo');
    expect(camera).toHaveAttribute('capture', 'environment');
    expect(camera).toHaveAttribute('accept', 'image/jpeg,image/png,image/webp');
    expect(screen.getByLabelText('Choisir une photo')).toHaveAttribute(
      'accept',
      'image/jpeg,image/png,image/webp',
    );
  });

  it.each([
    ['photo.gif', 'image/gif', 2000, /JPEG, PNG ou WebP/],
    ['IMG_1.heic', 'image/heic', 2000, /HEIC/],
    ['gros.jpg', 'image/jpeg', 5 * 1024 * 1024 + 1, /5 Mo/],
  ])('refuse %s sans aucun appel réseau', async (name, type, size, message) => {
    server.resetHandlers(); // toute requête serait « non gérée » et ferait échouer le test
    const { user } = setup();
    await pick(user, photo(size, type, name));
    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
  });

  it('envoie la version réduite (type et taille mis à jour)', async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/media/upload-url/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(uploadUrlResponse, { status: 201 });
      }),
    );
    const small = new File([new Uint8Array(500)], 'photo.webp', { type: 'image/webp' });
    const { user } = setup({ options: { timing: TIMING, compress: async () => small } });
    await pick(user, photo(4_000_000));
    await screen.findByRole('img', { name: 'Photo envoyée' });
    expect(body).toEqual({ content_type: 'image/webp', size: 500 });
  });

  it('annonce la progression (aria-live) et permet d’annuler', async () => {
    let signal: AbortSignal | undefined;
    const uploader = vi.fn((_u: unknown, _f: File, o?: UploadOptions) => {
      signal = o?.signal;
      o?.onProgress?.(40);
      return new Promise<void>(() => undefined);
    });
    const { user } = setup({ options: { timing: TIMING, compress: identity, uploader } });
    await pick(user, photo());
    const status = await screen.findByText(/Envoi en cours : 40 %/);
    expect(status.closest('[aria-live]')).not.toBeNull();
    expect(screen.getByRole('progressbar', { name: /envoi/i })).toHaveAttribute(
      'aria-valuenow',
      '40',
    );

    await user.click(screen.getByRole('button', { name: 'Annuler' }));
    expect(signal?.aborted).toBe(true);
    expect(await screen.findByLabelText('Choisir une photo')).toBeInTheDocument();
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });

  it('redonne le focus à l’alerte d’erreur', async () => {
    const { user } = setup();
    await pick(user, photo(2000, 'image/gif', 'a.gif'));
    const alert = await screen.findByRole('alert');
    await waitFor(() => expect(alert).toHaveFocus());
  });

  describe('étape 1 : URL d’envoi', () => {
    it.each([
      [403, 'not_professional', /réservé aux comptes professionnels/, false],
      [429, 'rate_limited', /Trop de tentatives/, true],
      [500, 'server_error', /problème/, true],
    ])('erreur %i %s', async (status, code, message, retry) => {
      server.use(
        http.post(`${API}/api/v1/media/upload-url/`, () =>
          HttpResponse.json(apiError(code, 'x'), { status, headers: { 'Retry-After': '30' } }),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      expect(await screen.findByRole('alert')).toHaveTextContent(message);
      expect(!!screen.queryByRole('button', { name: 'Réessayer' })).toBe(retry);
      expect(!!screen.queryByRole('button', { name: 'Choisir une autre photo' })).toBe(!retry);
    });

    it('Réessayer relance l’étape qui a échoué', async () => {
      let n = 0;
      server.use(
        http.post(`${API}/api/v1/media/upload-url/`, () =>
          ++n === 1
            ? HttpResponse.json(apiError('server_error', 'x'), { status: 500 })
            : HttpResponse.json(uploadUrlResponse, { status: 201 }),
        ),
      );
      const { user, onReady } = setup();
      await pick(user, photo());
      await user.click(await screen.findByRole('button', { name: 'Réessayer' }));
      await screen.findByRole('img', { name: 'Photo envoyée' });
      expect(n).toBe(2);
      expect(onReady).toHaveBeenCalledTimes(1);
    });
  });

  describe('étape 2 : stockage', () => {
    it('Réessayer ne redemande pas d’URL tant qu’elle est valable (même fichier, même média)', async () => {
      let urls = 0;
      let stores = 0;
      server.use(
        http.post(`${API}/api/v1/media/upload-url/`, () => {
          urls++;
          return HttpResponse.json(uploadUrlResponse, { status: 201 });
        }),
        http.post(STORAGE_URL, () =>
          ++stores === 1 ? HttpResponse.error() : new HttpResponse(null, { status: 204 }),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      expect(await screen.findByRole('alert')).toHaveTextContent(/envoi a échoué/);
      await user.click(screen.getByRole('button', { name: 'Réessayer' }));
      await screen.findByRole('img', { name: 'Photo envoyée' });
      expect([urls, stores]).toEqual([1, 2]);
    });

    it('redemande une URL quand celle-ci a expiré (expires_in dépassé)', async () => {
      let urls = 0;
      let stores = 0;
      let clock = 1_000_000;
      server.use(
        http.post(`${API}/api/v1/media/upload-url/`, () => {
          urls++;
          return HttpResponse.json({ ...uploadUrlResponse, expires_in: 600 }, { status: 201 });
        }),
        http.post(STORAGE_URL, () =>
          ++stores === 1 ? HttpResponse.error() : new HttpResponse(null, { status: 204 }),
        ),
      );
      const { user } = setup({ options: { timing: TIMING, compress: identity, now: () => clock } });
      await pick(user, photo());
      await screen.findByRole('alert');
      clock += 601_000;
      await user.click(screen.getByRole('button', { name: 'Réessayer' }));
      await screen.findByRole('img', { name: 'Photo envoyée' });
      expect(urls).toBe(2);
    });

    it('un 403 du stockage (signature expirée) déclenche une nouvelle URL, une seule fois automatiquement', async () => {
      let urls = 0;
      let stores = 0;
      server.use(
        http.post(`${API}/api/v1/media/upload-url/`, () => {
          urls++;
          return HttpResponse.json(uploadUrlResponse, { status: 201 });
        }),
        http.post(STORAGE_URL, () =>
          ++stores === 1
            ? new HttpResponse('<Error/>', { status: 403 })
            : new HttpResponse(null, { status: 204 }),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      await screen.findByRole('img', { name: 'Photo envoyée' });
      expect(urls).toBe(2);
    });

    it('un refus persistant du stockage affiche une erreur avec Réessayer', async () => {
      server.use(http.post(STORAGE_URL, () => new HttpResponse('<Error/>', { status: 403 })));
      const { user } = setup();
      await pick(user, photo());
      expect(await screen.findByRole('alert')).toHaveTextContent(/envoi a échoué/);
      expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
    });
  });

  describe('étape 3 : confirmation', () => {
    it('réessaie après un court délai sur 409 upload_missing', async () => {
      let n = 0;
      server.use(
        http.post(`${API}/api/v1/media/${MEDIA_ID}/complete/`, () =>
          ++n < 3
            ? HttpResponse.json(apiError('upload_missing', 'x'), { status: 409 })
            : HttpResponse.json(uploadedMedia),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      await screen.findByRole('img', { name: 'Photo envoyée' });
      expect(n).toBe(3);
    });

    it('affiche une erreur avec Réessayer quand upload_missing persiste', async () => {
      server.use(
        http.post(`${API}/api/v1/media/${MEDIA_ID}/complete/`, () =>
          HttpResponse.json(apiError('upload_missing', 'x'), { status: 409 }),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      expect(await screen.findByRole('alert')).toHaveTextContent(
        /n’est pas arrivée|n'est pas arrivée/,
      );
      expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
    });

    it.each([
      [422, 'invalid_image', /pas une image valide/],
      [400, 'file_too_large', /5 Mo/],
      [403, 'not_professional', /réservé aux comptes professionnels/],
    ])(
      '%i %s : message précis, pas de Réessayer, autre photo proposée',
      async (status, code, message) => {
        server.use(
          http.post(`${API}/api/v1/media/${MEDIA_ID}/complete/`, () =>
            HttpResponse.json(apiError(code, 'x'), { status }),
          ),
        );
        const { user } = setup();
        await pick(user, photo());
        expect(await screen.findByRole('alert')).toHaveTextContent(message);
        expect(screen.queryByRole('button', { name: 'Réessayer' })).not.toBeInTheDocument();
        await user.click(screen.getByRole('button', { name: 'Choisir une autre photo' }));
        expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
      },
    );
  });

  describe('étape 4 : miniatures', () => {
    it('affiche une erreur quand le traitement échoue, Réessayer reconfirme puis réussit', async () => {
      let completes = 0;
      let details = 0;
      server.use(
        http.post(`${API}/api/v1/media/${MEDIA_ID}/complete/`, () => {
          completes++;
          return HttpResponse.json(uploadedMedia);
        }),
        http.get(`${API}/api/v1/media/${MEDIA_ID}/`, () =>
          HttpResponse.json(++details === 1 ? { ...uploadedMedia, status: 'failed' } : readyMedia),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      expect(await screen.findByRole('alert')).toHaveTextContent(/traitement de la photo a échoué/);
      await user.click(screen.getByRole('button', { name: 'Réessayer' }));
      await screen.findByRole('img', { name: 'Photo envoyée' });
      expect(completes).toBe(2);
    });

    it('abandonne après le délai maximal, avec Réessayer', async () => {
      server.use(
        http.get(`${API}/api/v1/media/${MEDIA_ID}/`, () => HttpResponse.json(uploadedMedia)),
      );
      const { user } = setup({
        options: { timing: { ...TIMING, pollTimeoutMs: 40 }, compress: identity },
      });
      await pick(user, photo());
      expect(await screen.findByRole('alert')).toHaveTextContent(/prend trop de temps/);
      expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
    });

    it('supporte une coupure passagère pendant l’attente', async () => {
      let n = 0;
      server.use(
        http.get(`${API}/api/v1/media/${MEDIA_ID}/`, () =>
          ++n === 1 ? HttpResponse.error() : HttpResponse.json(readyMedia),
        ),
      );
      const { user } = setup();
      await pick(user, photo());
      await screen.findByRole('img', { name: 'Photo envoyée' });
    });

    it('arrête d’interroger quand le composant est démonté', async () => {
      let n = 0;
      server.use(
        http.get(`${API}/api/v1/media/${MEDIA_ID}/`, () => {
          n++;
          return HttpResponse.json(uploadedMedia);
        }),
      );
      const { user, unmount } = setup({
        options: {
          timing: { ...TIMING, pollDelaysMs: [20], pollTimeoutMs: 5000 },
          compress: identity,
        },
      });
      await pick(user, photo());
      await waitFor(() => expect(n).toBeGreaterThan(0));
      unmount();
      const at = n;
      await new Promise((r) => setTimeout(r, 120));
      expect(n).toBeLessThanOrEqual(at + 1); // au plus une requête déjà partie
    });
  });

  it('sait être réinitialisé après réussite (Changer de photo)', async () => {
    const { user } = setup();
    await pick(user, photo());
    await screen.findByRole('img', { name: 'Photo envoyée' });
    await user.click(screen.getByRole('button', { name: 'Changer de photo' }));
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
    expect(readyMedia.id).toBe(MEDIA_ID);
  });
});

describe('ImageUploader, session à renouveler', () => {
  afterEach(() => vi.restoreAllMocks());

  // FE-014 : « Réessayer » reprend désormais la session dans le délai ; passé le délai, inchangé.
  it('refresh coupé et délai passé : propose de se reconnecter, pas de réessayer', async () => {
    const clocks = fakeClocks();
    server.use(
      http.post(`${API}/api/v1/media/upload-url/`, () =>
        HttpResponse.json(apiError('token_not_valid', 'Expiré.'), { status: 401 }),
      ),
      http.post(`${API}/api/v1/auth/refresh/`, () => {
        clocks.advance(60_000);
        return HttpResponse.error();
      }),
      ...allMediaHandlers(),
    );
    const { user } = setup();
    await pick(user, photo());
    expect(await screen.findByRole('alert')).toHaveTextContent(/reconnecter/);
    expect(screen.getByRole('button', { name: 'Se reconnecter' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Réessayer' })).not.toBeInTheDocument();
  });
});
