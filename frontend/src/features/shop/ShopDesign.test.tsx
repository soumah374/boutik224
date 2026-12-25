import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, exampleProfile, server } from '../../test/server';
import { exampleShop, referentialHandlers } from '../../test/shopMocks';

const primaries = (container: HTMLElement) =>
  [...container.querySelectorAll('main [data-variant="primary"]')].map((el) => el.textContent);
const shopIs = (body: object, status = 200) =>
  http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(body, { status }));
const noShop = shopIs(apiError('not_found', 'Aucune vitrine.'), 404);

beforeEach(() =>
  server.use(
    ...referentialHandlers,
    http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
  ),
);

describe('Page des vitrines', () => {
  it('visiteur : une carte au motif, une seule action principale', async () => {
    const { container } = renderApp('/vitrines');
    await screen.findByRole('heading', { level: 1, name: 'Vitrines des artisans' });
    expect(primaries(container)).toEqual(['Se connecter']);
    expect(container.querySelectorAll('main svg pattern')).toHaveLength(1);
    expect(screen.getByRole('region', { name: 'Vous avez déjà une vitrine ?' })).toContainElement(
      screen.getByRole('link', { name: 'Se connecter' }),
    );
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('Ma vitrine : présentation', () => {
  it('rubriques nommées, numéro lisible, « Modifier » seule action principale', async () => {
    server.use(shopIs({ ...exampleShop, status: 'active' }));
    const { container } = renderApp('/vitrine', { withSession: true });
    await screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
    expect(primaries(container)).toEqual(['Modifier ma vitrine']);
    const info = screen.getByRole('region', { name: 'Informations' });
    expect(within(info).getByText('+224 622 12 34 56')).toBeInTheDocument();
    expect(await within(info).findByText('Couture et stylisme')).toBeInTheDocument();
    const hours = screen.getByRole('region', { name: "Horaires d'ouverture" });
    expect(within(hours).getAllByText('Fermé')).toHaveLength(6);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('sans vitrine : l’invitation dans une carte au motif', async () => {
    server.use(noShop);
    const { container } = renderApp('/vitrine', { withSession: true });
    await screen.findByRole('link', { name: 'Créer ma vitrine' });
    expect(primaries(container)).toEqual(['Créer ma vitrine']);
    expect(container.querySelectorAll('main svg pattern')).toHaveLength(1);
  });
});

describe('Formulaire de vitrine : présentation', () => {
  const open = async () => {
    server.use(noShop);
    const view = renderApp('/vitrine/nouvelle', { withSession: true });
    await screen.findByLabelText('Nom de la vitrine');
    return view;
  };

  it('quatre rubriques et une seule action principale', async () => {
    const { container } = await open();
    expect(screen.getAllByRole('heading', { level: 2 }).map((el) => el.textContent)).toEqual([
      'Votre activité',
      'Où vous trouver',
      "Horaires d'ouverture",
      'Vous joindre',
    ]);
    expect(primaries(container)).toEqual(['Créer ma vitrine']);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('téléphone et WhatsApp : indicatif +224 affiché, jamais répété', async () => {
    await open();
    for (const label of ['Téléphone', 'WhatsApp']) {
      const input = screen.getByLabelText(label);
      expect(input).toHaveAccessibleDescription('Indicatif +224');
      await userEvent.type(input, '+224 622 12 34 56');
      expect(input).toHaveValue('622 12 34 56');
    }
  });

  it('horaires : mots courts à l’écran, jour et plage dans le nom accessible', async () => {
    await open();
    const add = screen.getByRole('button', { name: 'Ajouter une plage le lundi' });
    expect(add).toHaveTextContent(/^Ajouter une plage$/);
    await userEvent.click(add);
    expect(screen.getByLabelText('Lundi, plage 1, ouverture')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Supprimer la plage 1 du lundi' })).toHaveTextContent(
      /^Supprimer$/,
    );
  });
});
