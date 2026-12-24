import { formatGnf } from './money';

describe('montants en GNF', () => {
  it.each([
    [150000, '150\u00a0000\u00a0GNF'],
    [0, '0\u00a0GNF'],
    [500, '500\u00a0GNF'],
    [1250000, '1\u00a0250\u00a0000\u00a0GNF'],
  ])('%i', (amount, expected) => {
    expect(formatGnf(amount)).toBe(expected);
  });

  it('n’utilise ni « FG » ni U+202F, absent des polices', () => {
    expect(formatGnf(2500000)).not.toMatch(/FG|\u202f/);
  });

  it('n’affiche pas de décimales', () => {
    expect(formatGnf(1999.6)).toBe('2\u00a0000\u00a0GNF');
  });
});

describe('montants invalides', () => {
  it.each([NaN, Infinity, -Infinity])('%d : un tiret, jamais « NaN » ni « ∞ »', (amount) => {
    expect(formatGnf(amount)).toBe('—');
  });

  it.each([-0, -0.4])('%d ne s’écrit pas « -0 »', (amount) => {
    expect(formatGnf(amount)).toBe('0\u00a0GNF');
  });
});
