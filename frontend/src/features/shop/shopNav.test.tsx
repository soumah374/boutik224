import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, exampleProfile, server } from '../../test/server';

describe('Entrée « Ma vitrine » du profil', () => {
  it('est proposée aux professionnels', async () => {
    server.use(
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role: 'pro' })),
    );
    renderApp('/profil', { withSession: true });
    expect(await screen.findByRole('link', { name: 'Ma vitrine' })).toHaveAttribute(
      'href',
      '/vitrine',
    );
  });

  it('est absente pour un client', async () => {
    renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { name: 'Mariama Diallo' });
    expect(screen.queryByRole('link', { name: 'Ma vitrine' })).not.toBeInTheDocument();
  });
});
