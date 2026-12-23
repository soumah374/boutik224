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

describe('ouvert ou fermé, heure de Conakry', () => {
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
