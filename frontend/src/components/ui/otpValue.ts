/** Règles de saisie du code à 6 chiffres, indépendantes de la position du curseur. */
export const CODE_LENGTH = 6;

/** Six chiffres isolés, éventuellement séparés au milieu (« 048 213 »). */
// Sans « lookbehind » : les Safari antérieurs à 16.4 ne le lisent pas.
const CODE_GROUP = /(?:^|\D)(\d{3}[\s-]?\d{3})(?!\d)/;

const digitsOf = (text: string) => text.replace(/\D/g, '');

/**
 * Code contenu dans un texte collé ou proposé par le téléphone : `null` s'il s'agit d'une saisie
 * partielle, `''` si le texte a trop de chiffres sans code reconnaissable (on ne devine pas :
 * le nom de la marque (il contient des chiffres) ou un numéro donneraient un code faux).
 */
export function pastedCode(text: string): string | null {
  const group = CODE_GROUP.exec(text)?.[1];
  if (group) return digitsOf(group);
  return digitsOf(text).length > CODE_LENGTH ? '' : null;
}

/** Vrai si `longer` est `shorter` avec un seul caractère ajouté ; renvoie ce caractère. */
function addedChar(shorter: string, longer: string): string | undefined {
  if (longer.length !== shorter.length + 1) return undefined;
  const at = [...longer].findIndex((char, i) => char !== shorter[i]);
  return longer.slice(0, at) + longer.slice(at + 1) === shorter ? longer[at] : undefined;
}

/** Nouveau code après une modification du champ, `raw` étant le texte qu'il contient. */
export function nextCode(value: string, raw: string, inserted = false): string {
  const digits = digitsOf(raw);
  // Code inséré d'un bloc à la suite de la saisie (proposition du clavier).
  if (digits.startsWith(value) && digits.length - value.length >= CODE_LENGTH) {
    return digits.slice(value.length, value.length + CODE_LENGTH);
  }
  // Une frappe ou un effacement isolé vaut toujours pour la fin, où qu'ait été le curseur.
  const typed = addedChar(value, digits);
  if (typed !== undefined) return (value + typed).slice(0, CODE_LENGTH);
  // Une insertion n'efface jamais : « 12 » tout sélectionné puis « 2 » donne « 2 ».
  if (!inserted && addedChar(digits, value) !== undefined) return value.slice(0, -1);
  const code = pastedCode(raw) ?? digits;
  // Texte trop long sans code reconnaissable : la saisie ne change pas.
  return code === '' && digits !== '' ? value : code;
}
