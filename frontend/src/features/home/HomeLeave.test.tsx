/**
 * FE-015 : une position reçue après avoir quitté l'accueil ne change jamais l'adresse. La page
 * suivante est chargée à la demande : l'adresse a déjà changé alors que l'accueil est encore là.
 */
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StrictMode, useLayoutEffect } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { AppProviders } from '../../app/AppProviders';
import { createServices } from '../../app/services';
import '../../i18n';
import { memoryStorage, renderApp } from '../../test/render';
import { API, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';
import HomePage from './HomePage';

/** La vitrine d'exemple, dont le code n'arrive que quand le test le décide. */
const chunk = vi.hoisted(() => {
  let arrive = () => {};
  const arrived = new Promise<void>((resolve) => (arrive = resolve));
  return { arrived, arrive: () => arrive() };
});
vi.mock('../shop-public/PublicShopPage', async () => {
  await chunk.arrived;
  return { default: () => <h1>Page arrivée</h1> };
});

/** « Mes cartes » remplacée par une page qui agit à l'instant exact où elle s'affiche. */
const shown = vi.hoisted(() => ({ run: () => {} }));
vi.mock('../loyalty/CardsPage', () => ({
  default: function ShownPage() {
    // Pendant la validation React : le nouvel écran est posé, les `useEffect` ne sont pas nettoyés.
    useLayoutEffect(() => shown.run(), []);
    return <h1>Cartes affichées</h1>;
  },
}));

/** Position demandée depuis l'accueil, qui n'arrive que quand le test la donne. */
async function askPosition() {
  let answer: PositionCallback | undefined;
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { getCurrentPosition: (ok: PositionCallback) => void (answer = ok) },
  });
  renderApp('/');
  await userEvent.click(await screen.findByRole('button', { name: 'Près de chez moi' }));
  const coords = { latitude: 9.5049, longitude: -13.7151, accuracy: 30 };
  return () => answer!({ coords } as GeolocationPosition);
}

const address = () => screen.getByTestId('location').textContent;
const tap = (name: string) => userEvent.click(screen.getAllByRole('link', { name })[0]!);

beforeEach(() => server.use(...referentialHandlers));
afterEach(() => Reflect.deleteProperty(navigator, 'geolocation'));

describe('page suivante encore en chargement, accueil toujours affiché', () => {
  it('quitté puis retrouvé avant son arrivée : le bouton ne reste pas en attente', async () => {
    const give = await askPosition();
    await tap('Vitrine');
    act(give);
    await tap('Accueil');
    expect(address()).toBe('/');
    expect(screen.getByRole('button', { name: 'Près de chez moi' })).not.toHaveAttribute(
      'aria-busy',
    );
  });

  it('la position arrivée après le départ ne ramène pas à l’accueil', async () => {
    const give = await askPosition();
    await tap('Vitrine');
    expect(screen.getByRole('button', { name: 'Recherche de votre position…' })).toBeVisible();
    act(give);
    // L'accueil est encore à l'écran, l'adresse est déjà celle de la page demandée (FE-016).
    expect(address()).toBe('/shops/demo-aissatou');
    await act(async () => chunk.arrive());
    expect(await screen.findByRole('heading', { name: 'Page arrivée' })).toBeInTheDocument();
    expect(address()).toBe('/shops/demo-aissatou');
  });
});

describe('page suivante affichée avant le nettoyage de l’accueil', () => {
  it('la position arrivée à son affichage ne change pas l’adresse', async () => {
    const give = await askPosition();
    const arrival = vi.fn(give);
    shown.run = arrival;
    await tap('Mes cartes');
    expect(await screen.findByRole('heading', { name: 'Cartes affichées' })).toBeInTheDocument();
    expect(arrival).toHaveBeenCalled();
    // Un changement d'adresse demandé pendant la validation ne s'affiche qu'au rendu suivant.
    await act(async () => {});
    expect(address()).toBe('/cartes');
  });
});

it('page quittée puis rouverte : la réponse de la demande d’avant est ignorée', async () => {
  const give = await askPosition();
  shown.run = () => {};
  await tap('Mes cartes');
  await screen.findByRole('heading', { name: 'Cartes affichées' });
  await tap('Accueil');
  await screen.findByRole('button', { name: 'Près de chez moi' });
  act(give);
  expect(address()).toBe('/');
});

it('en StrictMode (développement), la position reçue sur l’accueil est appliquée', async () => {
  const coords = { latitude: 9.5049, longitude: -13.7151, accuracy: 30 };
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: {
      getCurrentPosition: (ok: PositionCallback) => ok({ coords } as GeolocationPosition),
    },
  });
  render(
    <StrictMode>
      <MemoryRouter>
        <AppProviders services={createServices({ baseUrl: API, storage: memoryStorage() })}>
          <HomePage demo={null} />
        </AppProviders>
      </MemoryRouter>
    </StrictMode>,
  );
  await userEvent.click(await screen.findByRole('button', { name: 'Près de chez moi' }));
  expect(screen.getByRole('combobox', { name: 'Votre quartier' })).toHaveValue(
    'kaloum/kaloum-boulbinet',
  );
});
