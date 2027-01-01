// @vitest-environment node
import { CONTACT, type ContactConfig } from './contact';
import { contactProblems } from './contactFormat';

// Valeurs manifestement factices : aucune coordonnée réelle ni plausible.
const valid: ContactConfig = {
  whatsapp: '+224600000000',
  phone: '+224300000000',
  email: 'aide@exemple.invalid',
  hours: [
    { from: 'mon', to: 'fri', open: '08:00', close: '12:00' },
    { from: 'mon', to: 'fri', open: '14:00', close: '17:00' },
    { from: 'sat', to: 'sat', open: '09:00', close: '13:00' },
  ],
};
const empty: ContactConfig = { whatsapp: '', phone: '', email: '', hours: [] };
const slot = { from: 'mon', to: 'fri', open: '08:00', close: '17:00' } as const;

describe('coordonnées de l’équipe', () => {
  it('le fichier livré est bien écrit (à corriger avant la mise en service sinon)', () => {
    expect(contactProblems(CONTACT)).toEqual([]);
  });

  it('accepte des coordonnées bien écrites, ou absentes', () => {
    expect(contactProblems(valid)).toEqual([]);
    expect(contactProblems(empty)).toEqual([]);
  });

  it.each([
    ['sans indicatif', '600000000'],
    ['avec des espaces', '+224 600 00 00 00'],
    ['un chiffre de moins', '+22460000000'],
    ['un chiffre de trop', '+2246000000000'],
    ['un autre pays', '+221600000000'],
    ['un premier chiffre impossible', '+224000000000'],
  ])('refuse un numéro %s', (_, number) => {
    expect(contactProblems({ ...empty, phone: number })).toEqual([expect.stringMatching(/^phone/)]);
    expect(contactProblems({ ...empty, whatsapp: number })).toEqual([
      expect.stringMatching(/^whatsapp/),
    ]);
  });

  it('WhatsApp : un mobile (6) ; un fixe (3) est refusé', () => {
    expect(contactProblems({ ...empty, whatsapp: '+224300000000' })).toHaveLength(1);
  });

  it.each(['aide', 'aide@', 'aide@exemple', 'aide @exemple.invalid', 'aide@exemple..invalid'])(
    'refuse l’adresse « %s »',
    (email) => {
      expect(contactProblems({ ...empty, email })).toEqual([expect.stringMatching(/^email/)]);
    },
  );

  it.each([
    ['heure mal écrite', [{ ...slot, open: '8h' }]],
    ['heure impossible', [{ ...slot, close: '24:30' }]],
    ['fermeture avant ouverture', [{ ...slot, open: '17:00', close: '08:00' }]],
    ['jours à l’envers', [{ ...slot, from: 'fri', to: 'mon' }]],
    ['jour inconnu', [{ ...slot, from: 'lundi' }]],
    ['plages qui se chevauchent', [slot, { ...slot, from: 'fri', to: 'sat', open: '16:00' }]],
  ])('refuse des horaires : %s', (_, hours) => {
    const problems = contactProblems({ ...empty, hours: hours as ContactConfig['hours'] });
    expect(problems.length).toBeGreaterThan(0);
    expect(problems.every((problem) => problem.startsWith('hours'))).toBe(true);
  });
});
