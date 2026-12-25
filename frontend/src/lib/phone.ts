/** Numéros guinéens à l'écran : l'API accepte la forme nationale et renvoie `+224622123456`. */

const INTERNATIONAL = /^\s*(?:\+|00)\s*(\d*)/;

/** Retire l'indicatif +224 saisi ou collé, et les séparateurs qu'il laisse en tête. */
export const stripPrefix = (value: string) =>
  value.replace(/^\s*\(?\s*(?:\+|00)\s*224/, '').replace(/^[\s.)-]+/, '');

/** Vrai dès que l'indicatif saisi ne peut plus devenir +224. */
export function isForeign(value: string): boolean {
  const code = INTERNATIONAL.exec(value)?.[1];
  return code ? !'224'.startsWith(code.slice(0, 3)) : false;
}

/** « +224 622 12 34 56 » ; un numéro étranger reste tel quel. */
export function formatPhone(value: string): string {
  if (isForeign(value)) return value;
  const digits = value.replace(/\D/g, '').replace(/^(?:00)?224(?=\d{9}$)/, '');
  const national = /^(\d{3})(\d{2})(\d{2})(\d{2})$/.exec(digits);
  return `+224 ${national ? national.slice(1).join(' ') : stripPrefix(value)}`;
}
