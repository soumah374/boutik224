import { openStatus } from './openStatus';

/** Mercredi 23 décembre 2026, à l'heure de Conakry (UTC+0). */
const wednesday = (time: string) => new Date(`2026-12-23T${time}:00Z`);
const hours = {
  wed: [
    ['08:00', '12:00'],
    ['14:00', '18:00'],
  ],
  fri: [['09:00', '13:00']],
};

// Les horaires sont à l'heure de Conakry (UTC+0). La machine de test est donc placée ailleurs, à
// l'est puis à l'ouest : remplacer UTC par l'heure locale fait alors échouer ces cas.
describe.each([
  ['Asia/Tokyo', -540],
  ['Pacific/Pago_Pago', 660],
])('ouvert ou fermé, heure de Conakry, machine à %s', (zone, offset) => {
  const before = process.env.TZ;
  beforeAll(() => {
    process.env.TZ = zone;
  });
  afterAll(() => {
    if (before === undefined) delete process.env.TZ;
    else process.env.TZ = before;
  });

  it('la machine n’est pas à l’heure de Conakry', () => {
    expect(new Date('2026-12-23T10:00:00Z').getTimezoneOffset()).toBe(offset);
  });

  it.each([
    ['07:59', { open: false, next: { inDays: 0, day: 'wed', time: '08:00' } }],
    ['08:00', { open: true, until: '12:00' }],
    ['12:00', { open: false, next: { inDays: 0, day: 'wed', time: '14:00' } }],
    ['17:59', { open: true, until: '18:00' }],
    ['18:00', { open: false, next: { inDays: 2, day: 'fri', time: '09:00' } }],
  ])('le mercredi à %s', (time, expected) => {
    expect(openStatus(hours, wednesday(time))).toEqual(expected);
  });

  it('un seul jour ouvré, déjà passé : la semaine suivante', () => {
    expect(openStatus({ wed: [['08:00', '09:00']] }, wednesday('10:00'))).toEqual({
      open: false,
      next: { inDays: 7, day: 'wed', time: '08:00' },
    });
  });

  it('le dimanche suit le samedi', () => {
    const sunday = new Date('2026-12-27T10:00:00Z');
    expect(openStatus({ sun: [['09:00', '11:00']] }, sunday)).toEqual({
      open: true,
      until: '11:00',
    });
  });

  it.each([{}, undefined, null, 'toujours', { wed: [] }, { wed: [['8h', '18h']] }])(
    'horaires absents ou illisibles : rien n’est affirmé (%j)',
    (value) => {
      expect(openStatus(value, wednesday('10:00'))).toBeUndefined();
    },
  );
});

describe('plages qui se suivent', () => {
  const night = { wed: [['18:00', '23:59']], thu: [['00:00', '02:00']] };
  const thursday = (time: string) => new Date(`2026-12-24T${time}:00Z`);

  it('contiguës : une seule ouverture, jusqu’à la dernière fermeture', () => {
    const split = {
      wed: [
        ['12:00', '18:00'],
        ['08:00', '12:00'],
      ],
    };
    expect(openStatus(split, wednesday('11:00'))).toEqual({ open: true, until: '18:00' });
  });

  it.each([
    ['22:00', wednesday('22:00')],
    ['23:59', wednesday('23:59')],
    ['le lendemain à 01:00', thursday('01:00')],
  ])('ouverture au-delà de minuit, %s : ferme à 02:00', (_when, now) => {
    expect(openStatus(night, now)).toEqual({ open: true, until: '02:00' });
  });

  it('après la fermeture de nuit : la suite de la nuit n’est pas une ouverture', () => {
    expect(openStatus(night, thursday('03:00'))).toEqual({
      open: false,
      next: { inDays: 6, day: 'wed', time: '18:00' },
    });
  });

  it('du dimanche soir au lundi matin', () => {
    const hours = { sun: [['20:00', '23:59']], mon: [['00:00', '01:00']] };
    expect(openStatus(hours, new Date('2026-12-27T22:00:00Z'))).toEqual({
      open: true,
      until: '01:00',
    });
    expect(openStatus(hours, new Date('2026-12-28T00:30:00Z'))).toEqual({
      open: true,
      until: '01:00',
    });
  });

  it('23:59 sans reprise à minuit : fermé à 23:59', () => {
    expect(openStatus({ wed: [['18:00', '23:59']] }, wednesday('23:59'))).toMatchObject({
      open: false,
    });
  });

  it('plusieurs jours d’affilée : le jour de fermeture est nommé', () => {
    const hours = {
      wed: [['00:00', '23:59']],
      thu: [['00:00', '23:59']],
      fri: [['00:00', '12:00']],
    };
    expect(openStatus(hours, wednesday('10:00'))).toEqual({
      open: true,
      until: '12:00',
      untilDay: 'fri',
    });
  });

  it('sans interruption toute la semaine : aucune fermeture annoncée', () => {
    const always = Object.fromEntries(
      ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((d) => [d, [['00:00', '23:59']]]),
    );
    expect(openStatus(always, wednesday('10:00'))).toEqual({ open: true });
  });
});
