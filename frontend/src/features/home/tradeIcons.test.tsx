import { render } from '@testing-library/react';
import { read } from '../../test/sources';
import { TradeIcon } from './tradeIcons';

/** Codes réellement servis par l'API : les données initiales du backend. */
const codes = (
  JSON.parse(read('../backend/apps/referentials/data/trades.json')) as { code: string }[]
).map((t) => t.code);

const drawing = (code: string) => render(<TradeIcon code={code} />).container.innerHTML;

describe('pictogramme d’un métier', () => {
  it('chaque métier du référentiel a le sien, décoratif', () => {
    const fallback = drawing('inconnu');
    expect(codes.length).toBeGreaterThanOrEqual(20);
    for (const code of codes) {
      expect(drawing(code), code).not.toBe(fallback);
    }
    expect(fallback).toContain('aria-hidden="true"');
  });

  it('un métier inconnu reçoit un repli neutre, même au nom d’objet JavaScript', () => {
    expect(drawing('constructor')).toBe(drawing('inconnu'));
    expect(drawing('__proto__')).toBe(drawing('inconnu'));
  });
});
