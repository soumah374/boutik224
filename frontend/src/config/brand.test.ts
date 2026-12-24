// @vitest-environment node
import i18n from '../i18n';
import { read, sourceFiles } from '../test/sources';
import { BRAND_NAME } from './brand';

describe('nom de marque', () => {
  it('n’est écrit qu’à un seul endroit', () => {
    const files = [...sourceFiles(/\.(tsx?|json|css)$/), 'index.html', 'vite.config.ts'];
    expect(files.filter((path) => read(path).includes(BRAND_NAME))).toEqual([
      'src/config/brand.ts',
    ]);
  });

  it('est repris dans les textes', () => {
    expect(i18n.t('auth.phone.haveCodeHint')).toContain(BRAND_NAME);
  });

  it('est repris dans la page et le manifeste', () => {
    expect(read('index.html')).toContain('<title>%BRAND_NAME%</title>');
    expect(read('vite.config.ts')).toMatch(/name: BRAND_NAME,\s*short_name: BRAND_NAME/);
  });
});
