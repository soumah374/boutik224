/** FE-042 : aide et contact. Aucun appel d'API ; coordonnées factices, posées par chaque test. */
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { CONTACT, type ContactConfig } from '../../config/contact';
import { renderApp } from '../../test/render';
import { read } from '../../test/sources';
import { API, exampleProfile, server } from '../../test/server';
import { referentialHandlers } from '../../test/shopMocks';

const original = { ...CONTACT };
const NONE: ContactConfig = { whatsapp: '', phone: '', email: '', hours: [] };
const ALL: ContactConfig = {
  whatsapp: '+224600000000',
  phone: '+224300000000',
  email: 'aide@exemple.invalid',
  hours: [
    { from: 'mon', to: 'fri', open: '08:00', close: '17:00' },
    { from: 'sat', to: 'sat', open: '09:00', close: '13:00' },
  ],
};
const contacts = (value: Partial<ContactConfig>) => Object.assign(CONTACT, NONE, value);

const requests: string[] = [];
const record = ({ request }: { request: Request }) => void requests.push(request.url);

beforeAll(() => import('./HelpPage'), 30_000);
beforeEach(() => {
  contacts({});
  requests.length = 0;
  server.events.on('request:start', record);
});
afterEach(() => {
  server.events.removeListener('request:start', record);
  Object.assign(CONTACT, original);
});

const title = () => screen.findByRole('heading', { level: 1, name: 'Aide et contact' });
const section = (name: string) => screen.getByRole('region', { name });
const contactSection = () => section('Contacter l’équipe');
/** La réponse d'une question, par son ancre. */
const answer = (id: string) => document.getElementById(id) as HTMLDetailsElement;

const SUBJECTS = [
  'Se connecter',
  'Ma vitrine',
  'Mes photos',
  'Mes cartes',
  'Mon compte et mes données',
];

describe('la page', () => {
  it.each([false, true])('s’ouvre sans appel d’API (session : %s)', async (withSession) => {
    renderApp('/aide', { withSession });
    expect(await title()).toBeVisible();
    expect(screen.getByTestId('location')).toHaveTextContent('/aide');
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(requests).toEqual([]);
  });

  it('groupe les questions par sujet, avec un sommaire', async () => {
    renderApp('/aide');
    await title();
    for (const name of SUBJECTS) {
      expect(within(section(name)).getByRole('heading', { level: 2, name })).toBeVisible();
    }
    const summary = screen.getByRole('navigation', { name: 'Sujets de l’aide' });
    expect(
      within(summary)
        .getAllByRole('link')
        .map((link) => link.getAttribute('href')),
    ).toEqual([
      '/aide#se-connecter',
      '/aide#ma-vitrine',
      '/aide#mes-photos',
      '/aide#mes-cartes',
      '/aide#mon-compte',
      '/aide#contact',
    ]);
  });

  it('chaque question est repliée et porte son lien direct', async () => {
    renderApp('/aide');
    await title();
    const questions = [...document.querySelectorAll('details')];
    expect(questions.length).toBeGreaterThanOrEqual(15);
    for (const question of questions) {
      expect(question.open).toBe(false);
      expect(question.id).toMatch(/^[a-z-]+$/);
      expect(question.querySelector(`a[href="/aide#${question.id}"]`)).not.toBeNull();
      expect(question.querySelectorAll('p').length).toBeGreaterThan(0);
    }
    expect(new Set(questions.map((question) => question.id)).size).toBe(questions.length);
    // Aucun texte manquant : ni clé de traduction, ni variable non remplacée.
    expect(document.querySelector('main')!.textContent).not.toMatch(/help\.|\{\{/);
  });

  it('un lien direct ouvre la réponse et y place le focus', async () => {
    renderApp('/aide#code-non-recu');
    await title();
    await waitFor(() => expect(answer('code-non-recu').open).toBe(true));
    expect(answer('code-non-recu').querySelector('summary')).toHaveFocus();
    expect(answer('comment-me-connecter').open).toBe(false);
  });

  it('un lien du sommaire mène au titre du sujet ; une ancre inconnue n’ouvre rien', async () => {
    const { visit } = renderApp('/aide#nimporte-quoi');
    await title();
    expect(document.querySelectorAll('details[open]')).toHaveLength(0);
    await visit('/aide#mes-photos');
    expect(screen.getByRole('heading', { level: 2, name: 'Mes photos' })).toHaveFocus();
  });

  it('suit une ancre touchée depuis la page', async () => {
    renderApp('/aide');
    await title();
    await userEvent.click(screen.getByText('Comment signaler une vitrine ?'));
    const link = within(answer('signaler-une-vitrine')).getByRole('link', {
      name: 'Voir les contacts',
    });
    await userEvent.click(link);
    expect(screen.getByRole('heading', { level: 2, name: 'Contacter l’équipe' })).toHaveFocus();
  });

  it('au retour arrière, ne remonte pas en haut', async () => {
    const { back } = renderApp('/aide');
    await title();
    await userEvent.click(screen.getByRole('link', { name: 'Mes photos' }));
    await back();
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/aide$/);
    expect(screen.getByRole('heading', { level: 1 })).not.toHaveFocus();
  });

  it('reste accessible', async () => {
    contacts(ALL);
    const { container } = renderApp('/aide#supprimer-mon-compte');
    await title();
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('ce qui est dit', () => {
  const text = (id: string) => answer(id).textContent;

  it('le code : l’équipe ne le demande jamais, et peut en donner un', async () => {
    renderApp('/aide');
    await title();
    const warning = screen.getByRole('note');
    // Vaut pour tout le monde, pas seulement l'équipe.
    expect(warning).toHaveTextContent(
      'Ne donnez votre code de connexion à personne. L’équipe ne le demande jamais, ni par message ni au téléphone.',
    );
    expect(text('code-secret')).not.toContain('renvoyez');
    expect(text('code-non-recu')).toContain('« J’ai un code de l’équipe »');
    expect(text('code-secret')).toContain('Vous le saisissez vous-même');
  });

  it('signaler : aucun bouton dans l’application, on renvoie à l’équipe', async () => {
    renderApp('/aide');
    await title();
    expect(text('signaler-une-vitrine')).toContain('pas encore de bouton');
  });

  it('supprimer son compte : le chemin dans le profil', async () => {
    renderApp('/aide');
    await title();
    const answered = answer('supprimer-mon-compte');
    expect(answered.textContent).toContain('« Supprimer mon compte »');
    expect(within(answered).getByRole('link', { name: 'Ouvrir mon profil' })).toHaveAttribute(
      'href',
      '/profil',
    );
  });

  it('créer sa vitrine : le bouton est nommé et le lien y mène', async () => {
    renderApp('/aide');
    await title();
    expect(text('creer-ma-vitrine')).toContain('« Présenter mon activité »');
    expect(
      within(answer('creer-ma-vitrine')).getByRole('link', { name: 'Présenter mon activité' }),
    ).toHaveAttribute('href', '/vitrine/nouvelle');
  });

  it('téléphone perdu : quoi déconnecter, et la carte SIM renvoie à l’équipe sans promesse', async () => {
    renderApp('/aide');
    await title();
    expect(text('mes-appareils')).toContain('« Appareil sans nom »');
    expect(text('mes-appareils')).toContain('déconnectez tous les autres');
    expect(text('mes-appareils')).toContain('carte SIM ? Contactez l’équipe.');
    expect(text('mes-appareils')).not.toMatch(/jours|heures|rappel/);
  });

  it('sans réseau : communes et métiers déjà vus compris', async () => {
    renderApp('/aide');
    await title();
    expect(text('sans-reseau')).toContain('communes');
    expect(text('sans-reseau')).not.toContain('Le reste demande le réseau');
  });

  it('sans vocabulaire technique', async () => {
    renderApp('/aide');
    await title();
    expect(document.querySelector('main')!.textContent).not.toMatch(/grisé|HEIC|JPEG|WebP|\bMo\b/);
  });

  it('les textes d’aide ne sont pas dans le fichier de départ', () => {
    // Le fichier lui-même : i18next fusionne les textes de la page dans l'objet importé.
    const initial = JSON.parse(read('src/i18n/fr.json')) as { help: object };
    expect(Object.keys(initial.help).sort()).toEqual(['fromLogin', 'link', 'short']);
  });

  it('ce qui n’existe pas encore est dit « bientôt », rien sur le QR à imprimer', async () => {
    renderApp('/aide');
    await title();
    expect(text('cartes-de-fidelite')).toMatch(/bientôt/);
    expect(document.querySelector('main')!.textContent).not.toMatch(/imprim/i);
  });
});

describe('contact', () => {
  const outside = () =>
    [...document.querySelectorAll('a')].filter((a) =>
      /^(tel:|mailto:|https:)/.test(a.getAttribute('href') ?? ''),
    );

  it('sans aucune coordonnée : « bientôt », aucun bouton, aucun horaire', async () => {
    contacts({ hours: ALL.hours });
    renderApp('/aide');
    await title();
    expect(contactSection()).toHaveTextContent('Les contacts de l’équipe arrivent bientôt.');
    expect(outside()).toEqual([]);
    expect(within(contactSection()).queryByRole('combobox')).not.toBeInTheDocument();
    expect(contactSection()).not.toHaveTextContent(/Lundi|08:00/);
  });

  it('avec tout : trois boutons, le numéro et l’adresse écrits, les horaires', async () => {
    contacts(ALL);
    renderApp('/aide');
    await title();
    const zone = within(contactSection());
    const call = zone.getByRole('link', { name: 'Appeler' });
    expect(call).toHaveAttribute('href', 'tel:+224300000000');
    expect(zone.getByRole('link', { name: 'Envoyer un e-mail' })).toHaveAttribute(
      'href',
      'mailto:aide@exemple.invalid',
    );
    const whatsapp = zone.getByRole('link', { name: 'Ouvrir WhatsApp' });
    expect(whatsapp).toHaveAttribute('target', '_blank');
    expect(whatsapp).toHaveAttribute('rel', 'noopener noreferrer');
    expect(contactSection()).toHaveTextContent('+224 300 00 00 00');
    expect(contactSection()).toHaveTextContent('+224 600 00 00 00');
    expect(contactSection()).toHaveTextContent('aide@exemple.invalid');
    expect(contactSection()).toHaveTextContent('Lundi à vendredi : 08:00 – 17:00');
    expect(contactSection()).toHaveTextContent('Samedi : 09:00 – 13:00');
    expect(contactSection()).toHaveTextContent(
      'Ces boutons ouvrent une autre application, en dehors de Boutik224.',
    );
    expect(contactSection()).toHaveTextContent(
      'N’écrivez jamais votre code de connexion dans un message.',
    );
    expect(contactSection()).not.toHaveTextContent('arrivent bientôt');
  });

  it.each([
    ['whatsapp', 'Ouvrir WhatsApp'],
    ['phone', 'Appeler'],
    ['email', 'Envoyer un e-mail'],
  ] as const)('seul « %s » est connu : un seul bouton', async (key, name) => {
    contacts({ [key]: ALL[key] });
    renderApp('/aide');
    await title();
    expect(outside()).toHaveLength(1);
    expect(within(contactSection()).getByRole('link', { name })).toBeVisible();
    expect(contactSection()).not.toHaveTextContent('Horaires');
  });
});

describe('message WhatsApp', () => {
  const sent = () => {
    const url = new URL(
      within(contactSection()).getByRole('link', { name: 'Ouvrir WhatsApp' }).getAttribute('href')!,
    );
    return { url, message: url.searchParams.get('text') };
  };
  const about = (topic: string) => `Bonjour, j’ai une question sur Boutik224. Sujet : ${topic}.`;

  beforeEach(() => contacts({ whatsapp: ALL.whatsapp }));

  it('ne porte que le sujet, même connecté', async () => {
    renderApp('/aide', { withSession: true });
    await title();
    const { url, message } = sent();
    expect(url.origin + url.pathname).toBe('https://wa.me/224600000000');
    expect([...url.searchParams.keys()]).toEqual(['text']);
    expect(message).toBe(about('Autre question'));
  });

  it('reprend le sujet de la réponse ouverte, et celui qu’on choisit', async () => {
    const { visit } = renderApp('/aide#compte-desactive');
    await title();
    await waitFor(() => expect(sent().message).toBe(about('Se connecter')));
    await visit('/aide#contact');
    expect(sent().message).toBe(about('Se connecter'));
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Votre sujet' }),
      'Mes photos',
    );
    expect(sent().message).toBe(about('Mes photos'));
  });

  it.each([
    ['Je ne reçois pas le code', 'code-non-recu', 'Se connecter'],
    ['L’écran dit « Trop d’essais »', 'trop-d-essais', 'Se connecter'],
    ['L’écran dit « Ce compte est désactivé »', 'compte-desactive', 'Se connecter'],
    ['Comment signaler une vitrine ?', 'signaler-une-vitrine', 'Ma vitrine'],
    ['J’ai perdu mon téléphone', 'mes-appareils', 'Mon compte et mes données'],
  ])('« Voir les contacts » depuis « %s » choisit son sujet', async (question, id, topic) => {
    renderApp('/aide');
    await title();
    await userEvent.click(screen.getByText(question));
    const contactsLink = () => within(answer(id)).getByRole('link', { name: 'Voir les contacts' });
    await userEvent.click(contactsLink());
    expect(sent().message).toBe(about(topic));
    // Un autre choix, puis le même lien : le sujet de la réponse revient.
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Votre sujet' }),
      'Autre question',
    );
    await userEvent.click(contactsLink());
    expect(sent().message).toBe(about(topic));
  });

  it('une autre réponse ouverte par son lien change le sujet', async () => {
    const { visit } = renderApp('/aide#compte-desactive');
    await title();
    await waitFor(() => expect(sent().message).toBe(about('Se connecter')));
    await visit('/aide#photo-refusee');
    expect(sent().message).toBe(about('Mes photos'));
  });

  it('ne reprend jamais l’adresse de la page', async () => {
    renderApp('/aide?jeton=secret#shops-123');
    await title();
    expect(sent().url.href).not.toMatch(/secret|123|aide/);
  });
});

describe('y aller', () => {
  const helpLink = async (name: string | RegExp) => screen.findByRole('link', { name });

  it('depuis l’accueil', async () => {
    server.use(...referentialHandlers);
    renderApp('/');
    await userEvent.click(await helpLink('Aide et contact'));
    expect(await title()).toBeVisible();
  });

  it('depuis le profil', async () => {
    renderApp('/profil', { withSession: true });
    expect(await helpLink('Aide et contact')).toHaveAttribute('href', '/aide');
  });

  it('depuis le profil hors ligne', async () => {
    server.use(http.get(`${API}/api/v1/me/`, () => HttpResponse.error()));
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    try {
      renderApp('/profil', { withSession: true });
      await screen.findByText('Hors ligne. Cet écran a besoin du réseau.');
      expect(await helpLink('Aide et contact')).toHaveAttribute('href', '/aide');
    } finally {
      vi.restoreAllMocks();
      act(() => void window.dispatchEvent(new Event('online')));
    }
  });

  const signedInAs = (role: string) => {
    server.use(
      ...referentialHandlers,
      http.get(`${API}/api/v1/me/`, () => HttpResponse.json({ ...exampleProfile, role })),
    );
    renderApp('/vitrine/nouvelle', { withSession: true });
  };

  it('depuis un refus qui renvoie à l’équipe', async () => {
    signedInAs('ambassador');
    expect(await screen.findByText(/adressez-vous à l’équipe Boutik224/)).toBeVisible();
    expect(await helpLink('Aide et contact')).toHaveAttribute('href', '/aide#contact');
  });

  it('pas depuis un refus sans suite', async () => {
    signedInAs('moderator');
    expect(await screen.findByText(/ne peut pas ouvrir de vitrine/)).toBeVisible();
    expect(screen.queryByRole('link', { name: 'Aide et contact' })).not.toBeInTheDocument();
  });

  it('depuis la connexion : numéro, puis code', async () => {
    renderApp('/connexion');
    const link = await helpLink('Aide : code non reçu ou compte bloqué');
    expect(link).toHaveAttribute('href', '/aide#se-connecter');
    await userEvent.type(screen.getByLabelText('Numéro de téléphone'), '622123456');
    await userEvent.click(screen.getByRole('button', { name: 'J’ai un code de l’équipe' }));
    await screen.findByRole('heading', { name: 'Saisissez votre code' });
    expect(await helpLink('Aide : code non reçu ou compte bloqué')).toHaveAttribute(
      'href',
      '/aide#code-non-recu',
    );
  });
});

describe('mise en ligne, photos, QR code et partage', () => {
  const text = (id: string) => answer(id).textContent;
  const links = (id: string) =>
    within(answer(id))
      .getAllByRole('link')
      .map((link) => link.getAttribute('href'));

  it.each([
    ['vitrine-visible', ['métier', 'quartier', 'photo', '« Mettre ma vitrine en ligne »']],
    ['ajouter-des-photos', ['« Photos de ma vitrine »', 'couverture', '10', '30']],
    ['ranger-mes-photos', ['« Photos de ma vitrine »', 'au moins une']],
    ['qr-code', ['« Mon QR code »', '« Télécharger »', '« Imprimer »', 'cesse de marcher']],
    ['partager-ma-vitrine', ['« Partager »', 'en ligne']],
  ])('%s', async (id, expected) => {
    renderApp('/aide');
    await title();
    for (const part of expected) expect(text(id)).toContain(part);
  });

  it('suspendue : renvoie à l’équipe, avec les contacts', async () => {
    renderApp('/aide');
    await title();
    expect(text('vitrine-visible')).toContain('suspendue');
    expect(links('vitrine-visible')).toContain('/aide#contact');
  });
});
