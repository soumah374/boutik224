import { emptyHours, hoursEqual, hoursFromApi, hoursToApi, validateHours } from './hours';

describe('horaires', () => {
  it("convertit l'API vers le formulaire et inversement, sans jours vides", () => {
    const form = hoursFromApi({
      mon: [
        ['08:00', '12:00'],
        ['14:00', '18:00'],
      ],
      sat: [],
    });
    expect(form.mon).toEqual([
      { start: '08:00', end: '12:00' },
      { start: '14:00', end: '18:00' },
    ]);
    expect(form.sat).toEqual([]);
    expect(hoursToApi(form)).toEqual({
      mon: [
        ['08:00', '12:00'],
        ['14:00', '18:00'],
      ],
    });
  });

  it('ignore une valeur inattendue venant du serveur', () => {
    expect(hoursFromApi(null)).toEqual(emptyHours());
    expect(hoursFromApi({ mon: 'ouvert', xyz: [['08:00', '09:00']], tue: [['8h', 3]] })).toEqual(
      emptyHours(),
    );
  });

  it('compare deux horaires', () => {
    const a = hoursFromApi({ mon: [['08:00', '12:00']] });
    expect(hoursEqual(a, hoursFromApi({ mon: [['08:00', '12:00']] }))).toBe(true);
    expect(hoursEqual(a, hoursFromApi({ mon: [['08:00', '13:00']] }))).toBe(false);
  });

  it('valide les plages', () => {
    const base = emptyHours();
    expect(validateHours(base)).toBeNull();
    expect(validateHours({ ...base, mon: [{ start: '08:00', end: '18:00' }] })).toBeNull();
    expect(validateHours({ ...base, tue: [{ start: '', end: '18:00' }] })).toEqual({
      day: 'tue',
      reason: 'incomplete',
    });
    expect(validateHours({ ...base, wed: [{ start: '18:00', end: '08:00' }] })).toEqual({
      day: 'wed',
      reason: 'order',
    });
    expect(validateHours({ ...base, wed: [{ start: '08:00', end: '08:00' }] })?.reason).toBe(
      'order',
    );
    expect(
      validateHours({
        ...base,
        thu: [
          { start: '08:00', end: '12:00' },
          { start: '11:00', end: '14:00' },
        ],
      }),
    ).toEqual({ day: 'thu', reason: 'overlap' });
    expect(
      validateHours({
        ...base,
        fri: [
          { start: '14:00', end: '15:00' },
          { start: '08:00', end: '09:00' },
        ],
      })?.reason,
    ).toBe('overlap');
    expect(
      validateHours({
        ...base,
        sun: [
          { start: '01:00', end: '02:00' },
          { start: '03:00', end: '04:00' },
          { start: '05:00', end: '06:00' },
          { start: '07:00', end: '08:00' },
        ],
      })?.reason,
    ).toBe('tooMany');
  });
});
