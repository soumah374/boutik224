import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, apiError, server } from '../../test/server';
import { allMediaHandlers } from '../media/mediaMocks';

const shop = (photos: { id: number; key: string }[], status = 'active') => ({
  id: 7,
  name: 'Atelier Mariama',
  status,
  trades: ['couture'],
  quartier: { code: 'almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: { lat: 9.5092, lng: -13.7122 },
  opening_hours: {},
  phone: '+224622123456',
  whatsapp_url: null,
  photos,
});
const photos = (n: number) =>
  Array.from({ length: n }, (_, i) => ({ id: i + 1, key: `shops/7/p${i + 1}.jpg` }));
const mine = (body: unknown, status = 200) =>
  http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(body as object, { status }));

describe('Photos de ma vitrine', () => {
  it('redirige vers la connexion sans session', async () => {
    renderApp('/vitrine/photos');
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument();
  });

  it('affiche un squelette puis les photos et le compteur, sans violation axe', async () => {
    server.use(mine(shop(photos(2))), ...allMediaHandlers());
    const { container } = renderApp('/vitrine/photos', { withSession: true });
    expect(
      await screen.findByRole('status', { name: 'Chargement des photos' }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole('heading', { name: 'Photos de ma vitrine' }),
    ).toBeInTheDocument();
    expect(within(screen.getByRole('main')).getAllByRole('listitem')).toHaveLength(2);
    expect(screen.getByText('2 photos sur 10')).toBeInTheDocument();
    expect(screen.getByLabelText('Choisir une photo')).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('indique l’absence de vitrine (404)', async () => {
    server.use(mine(apiError('not_found', 'Introuvable.'), 404));
    renderApp('/vitrine/photos', { withSession: true });
    expect(await screen.findByText(/pas encore de vitrine/)).toBeInTheDocument();
  });

  it('propose de réessayer après une erreur serveur', async () => {
    let n = 0;
    server.use(
      http.get(`${API}/api/v1/shops/mine/`, () =>
        ++n === 1
          ? HttpResponse.json(apiError('server_error', 'x'), { status: 500 })
          : HttpResponse.json(shop(photos(1))),
      ),
    );
    renderApp('/vitrine/photos', { withSession: true });
    await screen.findByRole('alert');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
  });

  it('à 10 photos, l’envoi est remplacé par un message de limite', async () => {
    server.use(mine(shop(photos(10))));
    renderApp('/vitrine/photos', { withSession: true });
    expect(await screen.findByText(/Limite de 10 photos atteinte/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Choisir une photo')).not.toBeInTheDocument();
  });

  describe('retrait', () => {
    it('demande confirmation puis retire la photo et actualise la liste', async () => {
      let list = photos(2);
      server.use(
        http.get(`${API}/api/v1/shops/mine/`, () => HttpResponse.json(shop(list))),
        http.delete(`${API}/api/v1/shops/7/photos/2/`, () => {
          list = list.slice(0, 1);
          return new HttpResponse(null, { status: 204 });
        }),
      );
      const user = userEvent.setup();
      renderApp('/vitrine/photos', { withSession: true });
      await screen.findByText('2 photos sur 10');
      await user.click(screen.getByRole('button', { name: 'Retirer la photo 2' }));
      expect(screen.getByText('Retirer cette photo ?')).toBeInTheDocument();
      await user.click(screen.getByRole('button', { name: 'Oui, retirer' }));
      expect(await screen.findByText('1 photo sur 10')).toBeInTheDocument();
    });

    it('permet de renoncer', async () => {
      server.use(mine(shop(photos(2))));
      const user = userEvent.setup();
      renderApp('/vitrine/photos', { withSession: true });
      await user.click(await screen.findByRole('button', { name: 'Retirer la photo 1' }));
      await user.click(screen.getByRole('button', { name: 'Non' }));
      expect(screen.queryByText('Retirer cette photo ?')).not.toBeInTheDocument();
      expect(within(screen.getByRole('main')).getAllByRole('listitem')).toHaveLength(2);
    });

    it('explique le refus 422 pour la dernière photo d’une vitrine active', async () => {
      server.use(
        mine(shop(photos(1))),
        http.delete(`${API}/api/v1/shops/7/photos/1/`, () =>
          HttpResponse.json(apiError('shop_incomplete', 'x', { missing: ['photo'] }), {
            status: 422,
          }),
        ),
      );
      const user = userEvent.setup();
      renderApp('/vitrine/photos', { withSession: true });
      await user.click(await screen.findByRole('button', { name: 'Retirer la photo 1' }));
      await user.click(screen.getByRole('button', { name: 'Oui, retirer' }));
      expect(await screen.findByRole('alert')).toHaveTextContent(
        /dernière photo d’une vitrine active|dernière photo d'une vitrine active/,
      );
      expect(within(screen.getByRole('main')).getAllByRole('listitem')).toHaveLength(1);
    });

    it('signale une coupure réseau', async () => {
      server.use(
        mine(shop(photos(2))),
        http.delete(`${API}/api/v1/shops/7/photos/1/`, () => HttpResponse.error()),
      );
      const user = userEvent.setup();
      renderApp('/vitrine/photos', { withSession: true });
      await user.click(await screen.findByRole('button', { name: 'Retirer la photo 1' }));
      await user.click(screen.getByRole('button', { name: 'Oui, retirer' }));
      expect(await screen.findByRole('alert')).toHaveTextContent(/Pas de connexion/);
    });
  });

  it('après l’envoi d’une photo, explique que le rattachement n’est pas encore possible (contrat actuel)', async () => {
    server.use(mine(shop(photos(1))), ...allMediaHandlers());
    let attached = 0;
    server.use(
      http.post(`${API}/api/v1/shops/7/photos/`, () => {
        attached++;
        return HttpResponse.json({ id: 9, key: 'x' }, { status: 201 });
      }),
    );
    const user = userEvent.setup({ applyAccept: false });
    renderApp('/vitrine/photos', { withSession: true });
    await user.upload(
      await screen.findByLabelText('Choisir une photo'),
      new File([new Uint8Array(2000)], 'p.jpg', { type: 'image/jpeg' }),
    );
    const note = await screen.findByRole('note', {}, { timeout: 5000 });
    expect(within(note).getByText(/pas encore disponible/)).toBeInTheDocument();
    await waitFor(() => expect(attached).toBe(0));
  });
});
