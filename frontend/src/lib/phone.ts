/** Numéros guinéens à l'écran : l'API accepte la forme nationale et renvoie `+224622123456`. */

const INTERNATIONAL = /^\s*(?:\+|00)\s*(\d*)/;

/** Retire l'indicatif +224 saisi ou collé, avec les séparateurs qui le suivent. */
export const stripPrefix = (value: string) =>
  value.replace(/^\s*\(?\s*(?:\+|00)\s*224[\s.)-]*/, '');

/** Vrai dès que l'indicatif saisi ne peut plus devenir +224. */
export function isForeign(value: string): boolean {
  const code = INTERNATIONAL.exec(value)?.[1];
  return code ? !'224'.startsWith(code.slice(0, 3)) : false;
}

/** « 622 12 34 56 » ; une saisie incomplète ou étrangère reste telle quelle, sans +224. */
export function nationalPhone(value: string): string {
  if (isForeign(value)) return value;
  const digits = value.replace(/\D/g, '').replace(/^(?:00)?224(?=\d{9}$)/, '');
  const parts = /^(\d{3})(\d{2})(\d{2})(\d{2})$/.exec(digits);
  return parts ? parts.slice(1).join(' ') : stripPrefix(value);
}

/** « +224 622 12 34 56 » ; un numéro étranger reste tel quel. */
export const formatPhone = (value: string) =>
  isForeign(value) ? value : `+224 ${nationalPhone(value)}`;
