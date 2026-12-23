import { act, cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '../i18n';
import { read } from '../test/sources';
import { renderApp } from '../test/render';
import { server } from '../test/server';
import { referentialHandlers } from '../test/shopMocks';

const KEY = 'boutik224.theme';
const root = document.documentElement;
/** Le script chargé avant le premier affichage, tel qu'il est livré. */
const prePaint = () => new Function(read('public/theme.js'))();

function systemDark(dark: boolean) {
  window.matchMedia = vi.fn((query: string) => ({
    matches: dark && query === '(prefers-color-scheme: dark)',
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia;
}

const metas = () =>
  ['#FBF5EA', '#171110'].map((content) => {
    const meta = Object.assign(document.createElement('meta'), { name: 'theme-color', content });
    document.head.append(meta);
    return meta;
  });

beforeEach(() => server.use(...referentialHandlers));
afterEach(() => {
  // Démonté d'abord : retirer l'attribut préviendrait sinon une page encore affichée.
  cleanup();
  root.removeAttribute('data-theme');
  document.head.querySelectorAll('meta[name="theme-color"]').forEach((meta) => meta.remove());
  Reflect.deleteProperty(window, 'matchMedia');
  vi.restoreAllMocks();
});

describe('choix du thème', () => {
  it('sans choix, on suit le système : rien n’est forcé ni mémorisé', async () => {
    systemDark(true);
    prePaint();
    renderApp('/');
    expect(await screen.findByRole('button', { name: 'Clair' })).toBeInTheDocument();
    expect(root).not.toHaveAttribute('data-theme');
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it('« Sombre » bascule toute la page par un seul attribut, et le choix est mémorisé', async () => {
    const [light, dark] = metas();
    // jsdom ne lit pas la feuille de style : la couleur du thème est posée à la main.
    root.style.setProperty('--bg', 'fond-choisi');
    renderApp('/');
    await userEvent.click(await screen.findByRole('button', { name: 'Sombre' }));
    expect(root).toHaveAttribute('data-theme', 'dark');
    expect(localStorage.getItem(KEY)).toBe('dark');
    // Aucun élément ne garde un thème à part : la page ne peut pas rester à moitié claire.
    expect(document.querySelectorAll('body [data-theme]')).toHaveLength(0);
    await userEvent.click(screen.getByRole('button', { name: 'Clair' }));
    expect(root).toHaveAttribute('data-theme', 'light');
    expect(localStorage.getItem(KEY)).toBe('light');
    expect([light!.content, dark!.content]).toEqual(['fond-choisi', 'fond-choisi']);
    root.style.removeProperty('--bg');
  });

  it('le choix survit à la visite suivante, posé avant le premier affichage', async () => {
    localStorage.setItem(KEY, 'dark');
    prePaint();
    expect(root).toHaveAttribute('data-theme', 'dark');
    renderApp('/');
    expect(await screen.findByRole('button', { name: 'Clair' })).toBeInTheDocument();
  });

  it('une valeur inconnue ou un stockage refusé ne cassent rien', () => {
    localStorage.setItem(KEY, '<script>');
    prePaint();
    expect(root).not.toHaveAttribute('data-theme');
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('x', 'SecurityError');
    });
    expect(() => act(prePaint)).not.toThrow();
  });

  /** Ce que reçoit un onglet quand un autre écrit dans le stockage. */
  const fromOtherTab = (key: string | null, newValue: string | null) =>
    act(() => void window.dispatchEvent(new StorageEvent('storage', { key, newValue })));

  it('un choix fait dans un autre onglet s’applique ici aussi', async () => {
    renderApp('/');
    await screen.findByRole('button', { name: 'Sombre' });
    fromOtherTab(KEY, 'dark');
    expect(root).toHaveAttribute('data-theme', 'dark');
    expect(await screen.findByRole('button', { name: 'Clair' })).toBeInTheDocument();
    // Ni une autre clé ni une valeur inconnue ne changent le thème.
    fromOtherTab('autre', 'light');
    fromOtherTab(KEY, '<script>');
    expect(root).toHaveAttribute('data-theme', 'dark');
    // Choix effacé ailleurs (ou stockage vidé) : on revient au système.
    fromOtherTab(null, null);
    expect(root).not.toHaveAttribute('data-theme');
    expect(await screen.findByRole('button', { name: 'Sombre' })).toBeInTheDocument();
  });

  it('script externe, dans l’en-tête, avant l’application : compatible avec une CSP stricte', () => {
    const html = read('index.html');
    const head = html.slice(0, html.indexOf('</head>'));
    expect(head).toContain('<script src="/theme.js"></script>');
    // Aucun script écrit dans la page.
    expect(html).not.toMatch(/<script(?![^>]*\ssrc=)[^>]*>/);
  });
});
