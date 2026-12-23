import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, apiError, server } from '../../test/server';
import { renderApp } from '../../test/render';
import { referentialHandlers } from '../../test/shopMocks';

// Après un départ, l'accueil charge les référentiels.
beforeEach(() => server.use(...referentialHandlers));

// Modules différés chargés d'avance : React les obtient aussitôt, au lieu de les recevoir après la
// fin du test qui les a demandés (avertissement act(...) dans le test suivant).
beforeAll(() =>
  Promise.all([
    import('../../demo/DemoFooter'),
    import('../../demo/HomeDemo'),
    import('../home/HomePage'),
    import('./ProfilePage'),
  ]),
);

async function openConfirmation() {
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Supprimer mon compte' }));
  return { user, dialog: await screen.findByRole('alertdialog') };
}

describe('Suppression du compte', () => {
  it("n'appelle pas le serveur avant la double confirmation", async () => {
    let calls = 0;
    server.use(
      http.delete(`${API}/api/v1/me/`, () => {
        calls++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { dialog } = await renderThenOpen();
    const confirm = within(dialog).getByRole('button', { name: 'Supprimer définitivement' });
    expect(confirm).toBeDisabled();
    expect(dialog).toHaveAccessibleName('Supprimer mon compte ?');
    expect(dialog).toHaveTextContent('irréversible');
    expect(calls).toBe(0);
  });

  it('place le focus dans la confirmation, et Annuler la referme sans rien envoyer', async () => {
    let calls = 0;
    server.use(
      http.delete(`${API}/api/v1/me/`, () => {
        calls++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, dialog } = await renderThenOpen();
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.click(within(dialog).getByRole('button', { name: 'Annuler' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Supprimer mon compte' })).toHaveFocus();
    expect(calls).toBe(0);
  });

  it('supprime après case cochée, purge les jetons et revient à l’accueil', async () => {
    let calls = 0;
    server.use(
      http.delete(`${API}/api/v1/me/`, () => {
        calls++;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, dialog } = await renderThenOpen();
    await user.click(within(dialog).getByRole('checkbox', { name: /Je comprends/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Supprimer définitivement' }));
    expect(
      await screen.findByRole('heading', { name: 'Trouvez les bonnes mains, près de chez vous.' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Connexion' })).not.toBeInTheDocument();
    expect(calls).toBe(1);
    expect(servicesRef.tokens.hasSession()).toBe(false);
    expect(servicesRef.storage?.getItem('boutik224.refresh')).toBeNull();
  });

  it('affiche une erreur et garde la session si la suppression échoue', async () => {
    server.use(
      http.delete(`${API}/api/v1/me/`, () =>
        HttpResponse.json(apiError('server_error', 'Erreur.'), { status: 500 }),
      ),
    );
    const { user, dialog } = await renderThenOpen();
    await user.click(within(dialog).getByRole('checkbox', { name: /Je comprends/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Supprimer définitivement' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Le service rencontre');
    expect(servicesRef.tokens.hasSession()).toBe(true);
  });

  it('est accessible, confirmation ouverte', async () => {
    const { dialog } = await renderThenOpen();
    expect(await axe(dialog.ownerDocument.body)).toHaveNoViolations();
  });
});

let servicesRef: ReturnType<typeof renderApp>['services'];
async function renderThenOpen() {
  servicesRef = renderApp('/profil', { withSession: true }).services;
  // Le pied de page d'essai est chargé à la demande : attendu avant toute analyse.
  await screen.findByText(/Données de démonstration ·/);
  return openConfirmation();
}
