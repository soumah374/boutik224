import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { renderApp } from '../../test/render';
import { API, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

const TERMS = 'Conditions d’utilisation';
const PRIVACY = 'Confidentialité';

function expectLinks(scope: HTMLElement) {
  expect(within(scope).getByRole('link', { name: TERMS })).toHaveAttribute('href', '/conditions');
  expect(within(scope).getByRole('link', { name: PRIVACY })).toHaveAttribute(
    'href',
    '/confidentialite',
  );
}

describe('liens vers les textes', () => {
  // L'accueil les demande.
  beforeEach(() => server.use(...referentialHandlers));

  it.each(['/', '/vitrines', '/cartes'])('pied de page public sur %s', async (path) => {
    renderApp(path);
    await screen.findByRole('heading', { level: 1 });
    expectLinks(screen.getByRole('contentinfo'));
  });

  it('Profil', async () => {
    renderApp('/profil', { withSession: true });
    await screen.findByRole('heading', { level: 1, name: 'Mariama Diallo' });
    expectLinks(screen.getByRole('main'));
  });

  it('aide', async () => {
    renderApp('/aide');
    await screen.findByRole('heading', { level: 1, name: 'Aide et contact' });
    expectLinks(screen.getByRole('main'));
  });

  it('connexion : à l’étape du numéro, qui est gardé au retour', async () => {
    const user = userEvent.setup();
    const { container } = renderApp('/connexion');
    await user.type(await screen.findByLabelText('Numéro de téléphone'), '620000000');
    expectLinks(screen.getByRole('main'));
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole('link', { name: PRIVACY }));
    await screen.findByRole('heading', { level: 1, name: 'Politique de confidentialité' });
    await user.click(screen.getByRole('link', { name: 'Retour à la connexion' }));
    expect(await screen.findByLabelText('Numéro de téléphone')).toHaveValue('620000000');
  });

  it('connexion : aucun lien à la saisie du code, pour ne pas la quitter d’un double toucher', async () => {
    const user = userEvent.setup();
    renderApp('/connexion');
    await user.type(await screen.findByLabelText('Numéro de téléphone'), '620000000');
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    await waitFor(() =>
      expect(screen.queryByRole('link', { name: TERMS })).not.toBeInTheDocument(),
    );
    expect(screen.queryByRole('link', { name: PRIVACY })).not.toBeInTheDocument();
  });

  it('case d’accord de la vitrine : les textes s’ouvrent à côté, la saisie reste', async () => {
    server.use(
      http.get(`${API}/api/v1/legal/`, () =>
        HttpResponse.json({
          published: false,
          terms_version: null,
          privacy_version: null,
          public_profile_version: null,
        }),
      ),
    );
    renderApp('/vitrine/nouvelle', { withSession: true });
    const box = await screen.findByRole('checkbox', { name: /J’ai compris/ });
    const form = box.closest('form')!;
    for (const name of [
      'Conditions d’utilisation (nouvelle fenêtre)',
      'Confidentialité (nouvelle fenêtre)',
    ]) {
      expect(within(form).getByRole('link', { name })).toHaveAttribute('target', '_blank');
    }
    expect(box).not.toBeChecked();
  });
});

it('le numéro gardé pour le retour est oublié en quittant les textes pour ailleurs', async () => {
  const user = userEvent.setup();
  const { services, visit } = renderApp('/connexion');
  await user.type(await screen.findByLabelText('Numéro de téléphone'), '620000000');
  await user.click(screen.getByRole('link', { name: PRIVACY }));
  await screen.findByRole('heading', { level: 1, name: 'Politique de confidentialité' });
  expect(services.loginResume.read()).toBeDefined();
  await visit('/conditions');
  expect(services.loginResume.read()).toBeDefined();
  await visit('/vitrines');
  await waitFor(() => expect(services.loginResume.read()).toBeUndefined());
});
