import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, exampleProfile, server } from '../../test/server';
import { renderApp } from '../../test/render';

describe('Profil : présentation de la maquette', () => {
  it('une seule action principale, « Enregistrer », et des rubriques nommées', async () => {
    const { container } = renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Mariama Diallo');
    const primary = container.querySelectorAll('main [data-variant="primary"]');
    expect([...primary].map((el) => el.textContent)).toEqual(['Enregistrer']);
    for (const name of ['Mes informations', 'Communications', 'Appareils connectés', 'Apparence']) {
      expect(screen.getByRole('heading', { level: 2, name })).toBeInTheDocument();
    }
  });

  it('professionnel : une rubrique « Votre vitrine » mène à sa vitrine', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
    );
    const { container } = renderApp('/profil', { withSession: true });
    const shop = await screen.findByRole('region', { name: 'Votre vitrine' });
    expect(within(shop).getByRole('link', { name: 'Ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it('client : pas de rubrique « Votre vitrine »', async () => {
    renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    expect(screen.queryByRole('region', { name: 'Votre vitrine' })).not.toBeInTheDocument();
  });
});
