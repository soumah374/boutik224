import { MAX_IMAGE_BYTES, validateImage } from './validateImage';

const file = (type: string, size = 1000, name = 'photo.jpg') =>
  new File([new Uint8Array(size)], name, { type });

describe('validateImage', () => {
  it.each(['image/jpeg', 'image/png', 'image/webp'])('accepte %s', (type) => {
    expect(validateImage(file(type))).toEqual({ ok: true });
  });

  it('accepte exactement 5 Mo et refuse 1 octet de plus', () => {
    expect(MAX_IMAGE_BYTES).toBe(5 * 1024 * 1024);
    expect(validateImage(file('image/jpeg', MAX_IMAGE_BYTES))).toEqual({ ok: true });
    expect(validateImage(file('image/jpeg', MAX_IMAGE_BYTES + 1))).toEqual({
      ok: false,
      reason: 'size',
    });
  });

  it('refuse un fichier vide', () => {
    expect(validateImage(file('image/jpeg', 0))).toEqual({ ok: false, reason: 'empty' });
  });

  it('refuse HEIC (le serveur ne le prend pas en charge), même sans type MIME', () => {
    expect(validateImage(file('image/heic'))).toEqual({ ok: false, reason: 'heic' });
    expect(validateImage(file('', 1000, 'IMG_0001.HEIC'))).toEqual({ ok: false, reason: 'heic' });
  });

  it.each(['image/gif', 'image/svg+xml', 'application/pdf', ''])('refuse le type %j', (type) => {
    expect(validateImage(file(type, 1000, 'x.bin'))).toEqual({ ok: false, reason: 'type' });
  });
});
