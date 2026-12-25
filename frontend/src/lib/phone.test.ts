import { formatPhone, isForeign, stripPrefix } from './phone';

describe('formatPhone', () => {
  it.each([
    ['+224622123456', '+224 622 12 34 56'],
    ['622123456', '+224 622 12 34 56'],
    ['622 12 34 56', '+224 622 12 34 56'],
    ['224622123456', '+224 622 12 34 56'],
    ['+33612345678', '+33612345678'],
    ['62212', '+224 62212'],
  ])('%s devient %s', (raw, shown) => expect(formatPhone(raw)).toBe(shown));
});

describe('stripPrefix', () => {
  it.each([
    ['+224-622-12-34-56', '622-12-34-56'],
    ['(+224) 622 12 34 56', '622 12 34 56'],
    ['00224622123456', '622123456'],
    ['-622', '622'],
    [') 622', '622'],
    ['622 12', '622 12'],
    ['+33 6 12', '+33 6 12'],
    ['+22', '+22'],
  ])('%s devient %s', (raw, kept) => expect(stripPrefix(raw)).toBe(kept));
});

describe('isForeign', () => {
  it.each([
    ['+33', true],
    ['0033', true],
    ['+225', true],
    ['+22', false],
    ['00', false],
    ['622', false],
    ['', false],
  ])('%s : %s', (raw, foreign) => expect(isForeign(raw)).toBe(foreign));
});
