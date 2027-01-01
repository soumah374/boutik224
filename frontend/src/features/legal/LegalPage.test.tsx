import { screen, within } from '@testing-library/react';
import { axe } from 'vitest-axe';
import { LEGAL } from '../../config/legal';
import { asDraft, asValidated } from '../../test/legal';
import '../../i18n';
import { renderApp } from '../../test/render';
import privacy from './texts/privacy.json';
import terms from './texts/terms.json';

const PAGES = [
  ['/conditions', 'Conditions d’utilisation', terms],
  ['/confidentialite', 'Politique de confidentialité', privacy],
] as const;

const page = (name: string) => screen.findByRole('heading', { level: 1, name });
// Le bandeau, pas le rappel réservé à l'impression.
const banner = () => screen.queryByRole('note');

describe.each(PAGES)('%s', (path, title, text) => {
  beforeEach(asDraft);

  // Le serveur simulé refuse toute requête imprévue : l'absence d'appel est vérifiée ici.
  it('s’ouvre sans connexion, sans appel, avec le bandeau de projet', async () => {
    const { container } = renderApp(path);
    await page(title);
    expect(banner()).toHaveTextContent('Projet, non validé');
    expect(screen.queryByText(/version du/i)).toHaveTextContent('Projet');
    expect(document.title).toContain(title);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('chaque partie a son titre et son résumé en tête', async () => {
    renderApp(path);
    await page(title);
    for (const section of text.sections) {
      const region = screen.getByRole('region', { name: section.title });
      const paragraphs = region.querySelectorAll('p, li');
      expect(paragraphs[0]).toHaveTextContent(/^En bref/);
      expect(paragraphs.length).toBeGreaterThan(1);
    }
  });

  it('les informations inconnues sont « à compléter », jamais inventées', async () => {
    renderApp(path);
    await page(title);
    const main = screen.getByRole('main');
    expect(within(main).getAllByText(/^à compléter : /).length).toBeGreaterThan(0);
    expect(main.textContent).not.toMatch(/\{[a-zA-Z]+\}/);
  });

  it('validé et complet : ni bandeau ni « à compléter »', async () => {
    asValidated();
    renderApp(path);
    await page(title);
    expect(banner()).not.toBeInTheDocument();
    expect(screen.queryByText(/à compléter/)).not.toBeInTheDocument();
    expect(screen.getByText('Version du 1er janvier 2027')).toBeInTheDocument();
  });

  it('marqué validé mais incomplet : reste un projet', async () => {
    asValidated();
    LEGAL.info.editor = '';
    renderApp(path);
    await page(title);
    expect(banner()).toHaveTextContent('Projet, non validé');
  });
});

it('les douze informations inconnues sont toutes demandées par les deux textes', () => {
  const all = JSON.stringify([terms, privacy]);
  for (const key of Object.keys(LEGAL.info)) expect(all).toContain(`{${key}}`);
});

it('les deux textes mènent l’un à l’autre', async () => {
  renderApp('/conditions');
  await page('Conditions d’utilisation');
  expect(
    within(screen.getByRole('main')).getByRole('link', { name: 'Politique de confidentialité' }),
  ).toHaveAttribute('href', '/confidentialite');
});

it('la confidentialité dit que le journal des actions de l’équipe est gardé', () => {
  const text = JSON.stringify(privacy);
  expect(text).toContain('journal des actions de l’équipe');
  expect(text).toContain('Il n’est jamais effacé');
});
