import { changeBetween, formatCount, formatDay, formatRate } from './figures';

describe('évolution', () => {
  it.each([
    [120, 100, { direction: 'up', percent: 20 }],
    [90, 100, { direction: 'down', percent: -10 }],
    [61, 61, { direction: 'same', percent: null }],
    [0, 0, { direction: 'same', percent: null }],
    // Parti de zéro : aucun pourcentage.
    [2, 0, { direction: 'up', percent: null }],
    // Autour d'un net négatif, un pourcentage n'a pas de sens.
    [-10, -20, { direction: 'up', percent: null }],
    [-10, 20, { direction: 'down', percent: null }],
    [0, 20, { direction: 'down', percent: -100 }],
  ])('%s après %s', (current, previous, expected) => {
    expect(changeBetween(current, previous)).toEqual(expected);
  });

  it.each([
    [null, 10],
    [10, null],
    [null, null],
  ])('sans comparaison : %s après %s', (current, previous) => {
    expect(changeBetween(current, previous)).toBeNull();
  });
});

it('écrit les nombres, les parts et les jours à la française', () => {
  expect(formatCount(1930)).toBe('1\u00a0930');
  expect(formatRate(0.7632)).toBe('76,3\u00a0%');
  expect(formatRate(1)).toBe('100\u00a0%');
  // Un jour UTC reste le même quel que soit le fuseau du téléphone.
  expect(formatDay('2026-12-02')).toBe('2 décembre 2026');
});
