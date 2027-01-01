// @vitest-environment node
/** Ce que les textes disent, et ne disent pas (revue QA de FE-043). */
import privacy from './texts/privacy.json';
import terms from './texts/terms.json';

const P = JSON.stringify(privacy);
const T = JSON.stringify(terms);
const part = (text: typeof privacy, id: string) =>
  JSON.stringify(text.sections.find((section) => section.id === id));

describe('confidentialité : rien que ce que le code garantit', () => {
  it('l’empreinte d’une visite : trois jours au plus (B1)', () => {
    expect(part(privacy, 'consultation')).toContain('trois jours au plus');
    expect(P).not.toContain('48 heures');
  });

  it('une demande jamais confirmée expire et son empreinte est effacée (B2)', () => {
    expect(P).not.toContain('jamais confirmée');
    expect(part(privacy, 'fidelite')).toContain('elle expire et cette empreinte est effacée');
  });

  it('adresse IP : aucune durée, celle de l’hébergement est à compléter (M1)', () => {
    expect(P).not.toContain('deux jours');
    expect(part(privacy, 'compte')).toContain('{serverLogRetention}');
  });

  it('ce qui reste après la suppression est dit en entier (M2)', () => {
    const left = part(privacy, 'suppression');
    for (const kept of [
      'journal des SMS : l’empreinte de votre numéro et ses deux derniers chiffres',
      '{smsLogRetention}',
      'codes donnés par l’équipe',
      'appareils',
      'signalements',
      'modération',
      'journal des actions de l’équipe',
      'preuves d’accord',
      'paiements',
      'passages',
    ]) {
      expect(left).toContain(kept);
    }
    expect(part(privacy, 'compte')).toContain('une empreinte du numéro');
  });

  it('un compte suspendu ne peut pas se supprimer seul (m8)', () => {
    expect(part(privacy, 'suppression')).toContain('Un compte suspendu');
  });

  it('dit aussi le SMS de solde sans compte, les destinataires et la durée du compte (m9)', () => {
    expect(part(privacy, 'fidelite')).toContain('avec ou sans compte');
    expect(part(privacy, 'fidelite')).toContain('pas aujourd’hui de moyen de le refuser');
    expect(part(privacy, 'destinataires')).toContain('le commerçant');
    expect(part(privacy, 'destinataires')).toContain('l’ambassadeur');
    expect(part(privacy, 'durees')).toContain('tant que vous ne les supprimez pas');
  });
});

describe('conditions : aucun engagement que rien ne tient', () => {
  it('pas de signalement à l’écran : renvoi vers l’aide (M3)', () => {
    expect(T).not.toContain('peut être signalé');
    expect(part(terms, 'contenus')).toContain('pas encore de bouton pour signaler');
    expect(part(terms, 'contenus')).toContain('Aide et contact');
  });

  it('le code d’un passage se donne au commerçant ; aucune promesse (m7)', () => {
    expect(T).not.toContain('Gardez vos codes');
    expect(T).not.toContain('ne le demande jamais');
    expect(T).not.toContain('seront ajoutées');
    expect(T).not.toContain('vous demande de nouveau');
    expect(part(terms, 'compte')).toContain('se donne au commerçant');
  });

  it('suppression : sauf compte suspendu (m8)', () => {
    expect(T).not.toContain('à tout moment');
    expect(part(terms, 'fin')).toContain('Un compte suspendu');
  });
});

describe('avec la mise en ligne, les photos et le QR code (FE-049)', () => {
  it('le commerçant met sa vitrine en ligne lui-même, avec ses conditions', () => {
    const shop = part(terms, 'vitrine');
    expect(shop).toContain('Vous la mettez vous-même en ligne');
    expect(shop).toContain('un métier, un quartier et une photo de présentation');
    expect(shop).toContain('renouveler le QR code : l’ancien ne marche plus');
  });

  it('une photo retirée reste visible à son adresse jusqu’à sa suppression', () => {
    expect(part(privacy, 'vitrine')).toContain('D’ici là, qui a son adresse peut encore la voir');
  });
});

describe('seconde relecture, phrase par phrase', () => {
  it('aucun écran des totaux : le texte ne dit pas que le commerçant les voit', () => {
    expect(P).not.toContain('Le commerçant voit');
    expect(part(privacy, 'consultation')).toContain('l’application ne les affiche pas encore');
  });

  it('le SMS de solde ne se refuse pas dans l’application', () => {
    expect(part(privacy, 'fidelite')).toContain(
      'pas aujourd’hui de moyen de le refuser dans l’application',
    );
  });

  it('après la suppression restent aussi les sauvegardes et les visites', () => {
    const left = part(privacy, 'suppression');
    for (const kept of ['copies de sauvegarde', 'visites de vérification', 'commissions']) {
      expect(left).toContain(kept);
    }
  });
});

describe('vitrine en ligne : elle ne se retire pas seule (N2)', () => {
  const said = 'Vous ne pouvez pas encore la retirer vous-même : il faut supprimer votre compte.';

  it('les conditions et la politique le disent', () => {
    expect(part(terms, 'vitrine')).toContain(said);
    expect(part(privacy, 'vitrine')).toContain(said);
  });
});
