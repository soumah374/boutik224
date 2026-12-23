/**
 * Couleurs écrites en dur dans un fichier. CSS et balisage (HTML, SVG) sont lus par déclaration ou
 * attribut ; TypeScript par son arbre syntaxique, pour ne chercher les noms de couleur que là où
 * ils colorent quelque chose (« Orange Money » ou `white-space` ne sont pas des couleurs).
 */
import ts from 'typescript';
import { withoutComments } from './sources';

/** Couleurs nommées de CSS (CSS Color 4), hors `transparent` et `currentColor`. */
const NAMED = `aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue
  blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson
  cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta
  darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray
  darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick
  floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey
  honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon
  lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink
  lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow
  lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple
  mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue
  mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
  palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
  powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen
  seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal
  thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen`.split(/\s+/);

// `(?!\()` : `tan()` est une fonction de calcul, pas la couleur `tan`.
const NAMED_WORD = new RegExp(`(?<![\\w.#-])(?:${NAMED.join('|')})(?![\\w(-])`, 'gi');

/** Notations de couleur : hexadécimale et fonctions (`color-mix()` sur variables reste permis). */
const NOTATION = new RegExp(
  [
    '#[0-9a-fA-F]{3,8}\\b',
    '\\b(?:rgba?|hsla?|oklch)\\(',
    '\\b(?:hwb|lab|lch|oklab|device-cmyk)\\(\\s*(?:[\\d.+-]|from\\b|none\\b|var\\()',
    '\\bcolor\\(\\s*(?:srgb|display-p3|a98-rgb|prophoto-rgb|rec2020|xyz|from)\\b',
  ].join('|'),
  // Les fonctions CSS sont insensibles à la casse : `RGB()` colore autant que `rgb()`.
  'gi',
);

const COLOUR_ATTRIBUTES = 'fill|stroke|stop-color|flood-color|lighting-color|color|bgcolor';
/** Propriétés (CSS en camelCase, attributs JSX) qui peuvent porter une couleur. */
const COLOUR_PROPERTY =
  /^(?:fill|stroke|fillStyle|strokeStyle|bgcolor|color|background\w*|border\w*|outline\w*|\w*Shadow|textDecoration\w*|columnRule\w*|\w*Color)$/;
const ACCENT = /var\(\s*--accent(?![\w-])/;

const stripReferences = (value: string) =>
  value.replace(/url\([^)]*\)/gi, ' ').replace(/var\(\s*--[\w-]+/g, ' ');

const namedIn = (value: string) => stripReferences(value).match(NAMED_WORD) ?? [];

interface Declaration {
  property: string;
  value: string;
}

/** Déclarations `propriété: valeur` d'une feuille de style ou d'un attribut `style`. */
function declarations(css: string): Declaration[] {
  const bare = withoutComments(css).replace(/url\([^)]*\)|'[^'\n]*'|"[^"\n]*"/g, ' ');
  return [...bare.matchAll(/(?<=^|[;{}])\s*([-\w]+)\s*:([^;{}]*)(?=[;}]|$)/g)].map((m) => ({
    property: m[1]!,
    value: m[2]!,
  }));
}

/** Contenus CSS et attributs de couleur d'un fichier HTML ou SVG. */
function markupDeclarations(source: string): Declaration[] {
  const bare = source.replace(/<!--[\s\S]*?-->/g, ' ');
  const attributes = [
    ...bare.matchAll(new RegExp(`\\s(${COLOUR_ATTRIBUTES})\\s*=\\s*(["'])([^"']*)\\2`, 'gi')),
  ].map((m) => ({ property: m[1]!.toLowerCase(), value: m[3]! }));
  const inline = [
    ...[...bare.matchAll(/\sstyle\s*=\s*(["'])([\s\S]*?)\1/gi)].map((m) => m[2]!),
    ...[...bare.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/gi)].map((m) => m[1]!),
  ];
  return [...attributes, ...inline.flatMap(declarations)];
}

function nameOf(node: ts.Node): string | undefined {
  if (ts.isIdentifier(node) || ts.isStringLiteral(node)) return node.text;
  if (ts.isPropertyAccessExpression(node)) return node.name.text;
  if (ts.isJsxNamespacedName(node)) return node.name.text;
  return undefined;
}

/** Nom de la propriété que ce nœud remplit (objet, attribut JSX, affectation, setAttribute…). */
function filledProperty(node: ts.Node): [string | undefined, ts.Node] | undefined {
  if (ts.isPropertyAssignment(node)) return [nameOf(node.name), node.initializer];
  if (ts.isJsxAttribute(node) && node.initializer) return [nameOf(node.name), node.initializer];
  if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.EqualsToken) {
    return [nameOf(node.left), node.right];
  }
  if (ts.isCallExpression(node) && node.arguments.length >= 2) {
    const method = nameOf(node.expression);
    if (method === 'setAttribute' || method === 'setProperty') {
      const [name, value] = node.arguments as unknown as [ts.Node, ts.Node];
      return [nameOf(name)?.replace(/-(\w)/g, (_, c: string) => c.toUpperCase()), value];
    }
  }
  return undefined;
}

/** Textes qu'une expression peut produire (les termes d'une comparaison n'en font pas partie). */
function textsIn(node: ts.Node): string[] {
  if (ts.isStringLiteralLike(node)) return [node.text];
  if (ts.isTemplateExpression(node)) {
    return [
      node.head.text,
      ...node.templateSpans.flatMap((span) => [...textsIn(span.expression), span.literal.text]),
    ];
  }
  if (ts.isConditionalExpression(node)) {
    return [...textsIn(node.whenTrue), ...textsIn(node.whenFalse)];
  }
  if (ts.isBinaryExpression(node)) {
    const operator = node.operatorToken.kind;
    const comparison =
      operator >= ts.SyntaxKind.FirstBinaryOperator &&
      operator <= ts.SyntaxKind.ExclamationEqualsEqualsToken;
    return comparison ? [] : [...textsIn(node.left), ...textsIn(node.right)];
  }
  return node.getChildren().flatMap(textsIn);
}

function typeScriptDeclarations(path: string, content: string): Declaration[] {
  const file = ts.createSourceFile(path, content, ts.ScriptTarget.Latest, true);
  const found: Declaration[] = [];
  const visit = (node: ts.Node) => {
    const filled = filledProperty(node);
    if (filled?.[0] && COLOUR_PROPERTY.test(filled[0])) {
      found.push(...textsIn(filled[1]).map((value) => ({ property: filled[0]!, value })));
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return found;
}

function declarationsOf(path: string, content: string): Declaration[] {
  if (path.endsWith('.css')) return declarations(content);
  if (/\.(svg|html)$/.test(path)) return markupDeclarations(content);
  return typeScriptDeclarations(path, content);
}

export function findColors(path: string, content: string): string[] {
  return [
    ...(withoutComments(content).match(NOTATION) ?? []),
    ...declarationsOf(path, content).flatMap(({ value }) => namedIn(value)),
  ];
}

/** Vrai si l'or sert de couleur de texte. */
export function usesAccentAsText(path: string, content: string): boolean {
  return declarationsOf(path, content).some(
    ({ property, value }) => property === 'color' && ACCENT.test(value),
  );
}
