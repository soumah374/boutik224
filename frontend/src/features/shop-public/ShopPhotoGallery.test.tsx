/** Photos de présentation sur la page publique : couverture en tête, les autres, en grand. */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';
import PublicShopPage from './PublicShopPage';
import { parseShop } from './publicShop';
import { readShop, saveShop } from './shopCache';

const SHOP = `${API}/api/v1/shops/7/`;
const NAME = 'Atelier Mariama';

const url = (n: number, width: number) => `https://media.example/${n}/${width}.webp`;
const photo = (n: number) => ({
  id: n,
  key: `cle-${n}`,
  images: Object.fromEntries(
    [200, 600, 1200].map((width) => [
      width,
      { url: url(n, width), width, height: (width * 3) / 4 },
    ]),
  ),
});
const photos = (count: number) => Array.from({ length: count }, (_, i) => photo(i + 1));
const serve = (list: unknown[]) =>
  server.use(
    http.get(SHOP, () => HttpResponse.json({ ...exampleShop, status: 'active', photos: list })),
  );

function open(storage = memoryStorage()) {
  const services = createServices({ baseUrl: API, storage, timeoutMs: 2000 });
  return render(
    <MemoryRouter initialEntries={['/shops/7']}>
      <AppProviders services={services}>
        <Routes>
          <Route path="/shops/:shopId" element={<PublicShopPage demo={null} demoShop={null} />} />
        </Routes>
      </AppProviders>
    </MemoryRouter>,
  );
}

const title = () => screen.findByRole('heading', { level: 1, name: NAME });
const slot = () => document.querySelector<HTMLElement>('[data-photo-slot]')!;
const cover = () =>
  screen.queryByRole('img', { name: `Photo principale de ${NAME}`, hidden: true });
const section = () => screen.queryByRole('region', { name: 'Photos de la vitrine' });

function connection(online: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(online);
  act(() => void window.dispatchEvent(new Event(online ? 'online' : 'offline')));
}

beforeEach(() => server.use(...referentialHandlers));
afterEach(() => {
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

describe('lecture des photos', () => {
  const parsed = (list: unknown) => parseShop({ ...exampleShop, photos: list })!.photos;

  it('dans l’ordre du serveur, sans clé, dix au plus', () => {
    const read = parsed(photos(12))!;
    expect(read.map(({ id }) => id)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
    expect(JSON.stringify(read)).not.toContain('cle-');
  });

  it('écarte ce qui n’est pas une image web affichable', () => {
    const script = { id: 2, images: { 600: { url: 'javascript:alert(1)', width: 600 } } };
    for (const list of [undefined, null, 'x', [null, { id: 1 }, script]])
      expect(parsed(list)).toEqual([]);
  });
});

describe('couverture', () => {
  it('la première photo en tête, choisie selon l’écran, chargée tout de suite', async () => {
    serve(photos(3));
    open();
    await title();
    const image = cover()!;
    expect(slot()).toContainElement(image);
    expect(image).toHaveAttribute('src', url(1, 600));
    expect(image.getAttribute('srcset')).toBe(
      `${url(1, 200)} 200w, ${url(1, 600)} 600w, ${url(1, 1200)} 1200w`,
    );
    expect(image).toHaveAttribute('sizes');
    expect(image).not.toHaveAttribute('loading', 'lazy');
    expect(image).toHaveAttribute('fetchpriority', 'high');
    expect(slot()).not.toHaveAttribute('aria-hidden');
  });

  it('sans photo : le motif reste, et aucune section', async () => {
    serve([]);
    open();
    await title();
    expect(slot()).toHaveAttribute('aria-hidden', 'true');
    expect(slot().querySelector('pattern')).not.toBeNull();
    expect(slot().querySelector('img, button')).toBeNull();
    expect(section()).not.toBeInTheDocument();
  });

  it('introuvable : le motif prend sa place ; redemandée au retour du réseau', async () => {
    serve(photos(1));
    open();
    await title();
    fireEvent.error(cover()!);
    expect(cover()).not.toBeInTheDocument();
    expect(slot().querySelector('pattern')).not.toBeNull();
    expect(slot().querySelector('button')).toBeNull();
    expect(slot()).toHaveAttribute('aria-hidden', 'true');
    connection(false);
    connection(true);
    await waitFor(() => expect(cover()).toBeInTheDocument());
  });
});

describe('les autres photos', () => {
  it('à la suite, en petit et à la demande, sans la couverture', async () => {
    serve(photos(3));
    const { container } = open();
    await title();
    const images = within(section()!).getAllByRole('presentation', { hidden: true });
    expect(images.map((img) => img.getAttribute('src'))).toEqual([url(2, 200), url(3, 200)]);
    for (const image of images) expect(image).toHaveAttribute('loading', 'lazy');
    expect(
      within(section()!)
        .getAllByRole('button')
        .map((button) => button.getAttribute('aria-label')),
    ).toEqual(['Agrandir la photo 2 sur 3', 'Agrandir la photo 3 sur 3']);
    // Métiers et réalisations se lisent encore : on les laisse arriver avant l'analyse.
    await act(() => delay(100));
    expect(await axe(container)).toHaveNoViolations();
  });

  it('une seule photo : la couverture, sans section', async () => {
    serve(photos(1));
    open();
    await title();
    expect(cover()).toBeInTheDocument();
    expect(section()).not.toBeInTheDocument();
  });

  it('introuvable : sa place reste, avec un emplacement neutre', async () => {
    serve(photos(2));
    open();
    await title();
    const button = within(section()!).getByRole('button');
    fireEvent.error(button.querySelector('img')!);
    expect(button.querySelector('img')).toBeNull();
    expect(button).toBeInTheDocument();
  });
});

describe('en grand', () => {
  const dialog = () => screen.getByRole('dialog');
  const shown = () => within(dialog()).getByRole('img');

  it('depuis la couverture : suivante, précédente, au clavier, puis fermer', async () => {
    const user = userEvent.setup();
    serve(photos(3));
    open();
    await title();
    const opener = screen.getByRole('button', { name: `Agrandir la photo principale de ${NAME}` });
    await user.click(opener);
    expect(dialog()).toHaveAccessibleName('Photo 1 sur 3');
    expect(shown()).toHaveAttribute('src', url(1, 1200));
    expect(shown()).toHaveAccessibleName(`${NAME} : photo 1 sur 3`);
    expect(within(dialog()).getByRole('button', { name: 'Photo précédente' })).toHaveAttribute(
      'aria-disabled',
      'true',
    );
    await user.click(within(dialog()).getByRole('button', { name: 'Photo suivante' }));
    expect(dialog()).toHaveAccessibleName('Photo 2 sur 3');
    await user.keyboard('{ArrowRight}{ArrowRight}');
    expect(dialog()).toHaveAccessibleName('Photo 3 sur 3');
    await user.keyboard('{ArrowLeft}');
    expect(shown()).toHaveAttribute('src', url(2, 1200));
    expect(await axe(dialog())).toHaveNoViolations();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it('depuis une vignette, fermée par son bouton ; une photo seule n’a pas de flèches', async () => {
    const user = userEvent.setup();
    serve(photos(3));
    open();
    await title();
    await user.click(screen.getByRole('button', { name: 'Agrandir la photo 3 sur 3' }));
    expect(dialog()).toHaveAccessibleName('Photo 3 sur 3');
    await user.click(within(dialog()).getByRole('button', { name: 'Fermer' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('une seule photo : pas de flèches', async () => {
    const user = userEvent.setup();
    serve(photos(1));
    open();
    await title();
    await user.click(screen.getByRole('button', { name: /Agrandir/ }));
    expect(within(dialog()).queryByRole('button', { name: 'Photo suivante' })).toBeNull();
  });

  it('photo illisible en grand : le dire', async () => {
    const user = userEvent.setup();
    serve(photos(1));
    open();
    await title();
    await user.click(screen.getByRole('button', { name: /Agrandir/ }));
    fireEvent.error(shown());
    expect(within(dialog()).getByText('Cette photo ne s’affiche pas.')).toBeInTheDocument();
  });
});

describe('copie hors ligne', () => {
  const shop = () => parseShop({ ...exampleShop, photos: photos(3) })!;

  it('ne garde aucune photo', () => {
    const storage = memoryStorage();
    saveShop(storage, shop());
    expect(storage.getItem('boutik224.shops')).not.toMatch(/media\.example|photos|cle-/);
    expect(readShop(storage, 7)!.shop.photos).toBeUndefined();
  });

  it('copie sans photos, hors ligne : la fiche et le motif, sans erreur', async () => {
    const storage = memoryStorage();
    saveShop(storage, shop());
    connection(false);
    open(storage);
    await title();
    expect(slot().querySelector('pattern')).not.toBeNull();
    expect(slot().querySelector('img')).toBeNull();
    expect(section()).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});

describe('visite répétée', () => {
  const kept = () => {
    const storage = memoryStorage();
    saveShop(storage, parseShop({ ...exampleShop, photos: photos(3) })!);
    return storage;
  };

  it('la place des autres photos est prise avant la réponse', async () => {
    server.use(http.get(SHOP, () => new Promise<never>(() => {})));
    open(kept());
    await title();
    expect(within(section()!).getAllByRole('listitem', { hidden: true })).toHaveLength(2);
    expect(within(section()!).queryByRole('button')).not.toBeInTheDocument();
    expect(section()!.querySelector('img')).toBeNull();
  });

  it('hors ligne : aucune place vide', async () => {
    const storage = kept();
    connection(false);
    open(storage);
    await title();
    expect(section()).not.toBeInTheDocument();
  });
});

describe('retour du téléphone', () => {
  it('ferme la vue en grand et laisse sur la vitrine', async () => {
    const user = userEvent.setup();
    serve(photos(3));
    const { back } = renderApp('/shops/7');
    await title();
    await user.click(screen.getByRole('button', { name: 'Agrandir la photo 2 sur 3' }));
    await user.click(screen.getByRole('button', { name: 'Photo suivante' }));
    await back();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(await title()).toBeInTheDocument();
  });
});

describe('visite répétée, serveur en échec', () => {
  it('aucune place vide ne reste', async () => {
    const storage = memoryStorage();
    saveShop(storage, parseShop({ ...exampleShop, photos: photos(3) })!);
    server.use(http.get(SHOP, () => HttpResponse.json({ code: 'x' }, { status: 500 })));
    open(storage);
    await title();
    await screen.findByRole('alert', undefined, { timeout: 5000 });
    expect(section()).not.toBeInTheDocument();
  });
});
