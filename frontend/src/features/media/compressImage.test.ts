import { compressImage, SKIP_BELOW_BYTES } from './compressImage';

const file = (size: number, type = 'image/jpeg', name = 'photo.jpg') =>
  new File([new Uint8Array(size)], name, { type });
const blob = (size: number, type = 'image/webp') => new Blob([new Uint8Array(size)], { type });

describe('compressImage', () => {
  it('ne touche pas aux petites images', async () => {
    const resize = vi.fn();
    const small = file(SKIP_BELOW_BYTES - 1);
    expect(await compressImage(small, { resize })).toBe(small);
    expect(resize).not.toHaveBeenCalled();
  });

  it('remplace par la version réduite quand elle est plus légère (nom conservé, extension suivant le type)', async () => {
    const big = file(3_000_000);
    const out = await compressImage(big, { resize: async () => blob(400_000, 'image/webp') });
    expect(out).not.toBe(big);
    expect(out.size).toBe(400_000);
    expect(out.type).toBe('image/webp');
    expect(out.name).toBe('photo.webp');
  });

  it('garde l’original quand le résultat est plus gros', async () => {
    const big = file(1_000_000);
    expect(await compressImage(big, { resize: async () => blob(1_200_000) })).toBe(big);
  });

  it('garde l’original quand le navigateur ne sait pas redimensionner (null) ou échoue', async () => {
    const big = file(2_000_000);
    expect(await compressImage(big, { resize: async () => null })).toBe(big);
    expect(
      await compressImage(big, {
        resize: async () => {
          throw new Error('decode');
        },
      }),
    ).toBe(big);
  });

  it('refuse un résultat dont le type n’est pas accepté par le serveur', async () => {
    const big = file(2_000_000);
    expect(await compressImage(big, { resize: async () => blob(10, 'image/avif') })).toBe(big);
  });

  it('demande un plus grand côté de 2048 px (taille de la copie maîtresse du serveur)', async () => {
    const resize = vi.fn(async () => blob(10));
    await compressImage(file(2_000_000), { resize });
    expect(resize).toHaveBeenCalledWith(expect.any(File), 2048);
  });
});
