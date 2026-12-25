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
  it('la fiche du modèle : motif et métier, nom, statut, lieu, numéro, horaires', async () => {
    server.use(shopIs({ ...exampleShop, status: 'active' }));
    const { container } = renderApp('/vitrine', { withSession: true });
    await screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
    expect(container.querySelector('main [data-photo-slot] svg pattern')).not.toBeNull();
    expect(await screen.findByRole('list', { name: 'Métiers' })).toHaveTextContent(
      'Couture et stylisme',
    );
    expect(screen.getByText('Active')).toBeInTheDocument();
    expect(screen.getByText('Couture sur mesure et retouches.')).toBeInTheDocument();
    expect(screen.getByText('Almamya, Kaloum')).toBeInTheDocument();
    expect(screen.getByText('+224 622 12 34 56')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Voir tous les horaires' }));
    expect(screen.getByText('08:00 – 18:00')).toBeInTheDocument();
    expect(
      await screen.findByRole('heading', { name: 'Avis de démonstration' }),
    ).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('à la place des contacts : « Modifier », puis la vitrine publique', async () => {
    server.use(shopIs({ ...exampleShop, status: 'active' }));
    const { container } = renderApp('/vitrine', { withSession: true });
    const bar = await screen.findByRole('region', { name: 'Gérer ma vitrine' });
    expect(
      within(bar)
        .getAllByRole('link')
        .map((el) => el.textContent),
    ).toEqual(['Modifier', 'Vue publique']);
    const primary = container.querySelectorAll('[data-variant="primary"]');
    expect([...primary].map((el) => el.textContent)).toEqual(['Modifier']);
    expect(within(bar).getByRole('link', { name: 'Modifier ma vitrine' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Contacter' })).not.toBeInTheDocument();
    expect(screen.getByText('L’ajout de photos arrive bientôt.')).toBeInTheDocument();
  });

  const allDay = Object.fromEntries(
    ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((day) => [day, [['00:00', '23:59']]]),
  );

  it.each([
    ['active', true, 'L’ajout de photos arrive bientôt.'],
    ['registered', true, "Les photos et l'activation de la vitrine arrivent bientôt."],
    ['suspended', false, null],
    ['closed', false, null],
  ])('statut %s : ouverture affichée %s, note juste', async (status, open, note) => {
    server.use(shopIs({ ...exampleShop, status, opening_hours: allDay }));
    renderApp('/vitrine', { withSession: true });
    await screen.findByRole('heading', { level: 1, name: 'Atelier Mariama' });
    expect(screen.queryAllByText(/^(Ouvert|Fermé) maintenant$/)).toHaveLength(open ? 1 : 0);
    if (note) expect(screen.getByText(note)).toBeInTheDocument();
    else expect(screen.queryByText(/bientôt/)).not.toBeInTheDocument();
  });

  it('valeurs que la fiche ne sait pas lire : le propriétaire en est averti', async () => {
    server.use(
      shopIs({ ...exampleShop, status: 'archived', trades: ['couture', 'xyz'], phone: '12' }),
    );
    renderApp('/vitrine', { withSession: true });
    expect(await screen.findByText('Non renseigné : téléphone.')).toBeInTheDocument();
    // Un métier retiré du référentiel garde son code ; un statut inconnu n'affiche pas sa clé.
    expect(await screen.findByText('xyz')).toBeInTheDocument();
    expect(screen.queryByText(/shop\.status/)).not.toBeInTheDocument();
  });

  it('vitrine incomplète : dit ce qui n’est pas renseigné', async () => {
    server.use(
      shopIs({
        ...exampleShop,
        description: '',
        trades: [],
        quartier: null,
        commune: null,
        phone: null,
        whatsapp_url: null,
        opening_hours: {},
      }),
    );
    renderApp('/vitrine', { withSession: true });
    expect(
      await screen.findByText(
        "Non renseigné : métiers, description, quartier, téléphone, horaires d'ouverture.",
      ),
    ).toBeInTheDocument();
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
