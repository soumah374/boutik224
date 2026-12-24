// @vitest-environment node
import { findColors, usesAccentAsText } from '../test/findColors';

describe('détecteur de couleurs en dur', () => {
  it.each([
    ['a.css', '.a { color: teal; }'],
    ['a.css', '.a { border: 1px solid darkred }'],
    ['a.css', '.a { background: lightgray; }'],
    ['a.css', '.a { color: Crimson }'],
    ['a.css', '.a { --mine: rebeccapurple; }'],
    ['a.css', '.a { background: linear-gradient(navy, var(--bg)); }'],
    ['a.css', '.a { color: color-mix(in srgb, red 50%, var(--bg)); }'],
    ['a.css', '.a { color: hwb(0 0% 0%); }'],
    ['a.css', '.a { color: oklab(0.5 0.1 0.1); }'],
    ['a.css', '.a { color: color(srgb 1 0 0); }'],
    ['a.css', '.a { color: lab(50% 40 59.5); }'],
    ['a.css', '.a { color: #abc; }'],
    ['a.tsx', "const A = () => <p style={{ color: 'red' }} />;"],
    ['a.tsx', "const A = () => <p style={{ background: 'white' }} />;"],
    ['a.tsx', "const A = (p: P) => <p style={{ color: p.ok ? 'green' : 'var(--text)' }} />;"],
    ['a.tsx', 'const A = () => <path fill="black" />;'],
    ['a.tsx', 'const A = () => <path stroke={"navy"} />;'],
    ['a.tsx', 'const A = () => <stop stopColor="gold" />;'],
    ['a.tsx', 'const A = () => <Icon color="tomato" />;'],
    ['a.ts', "const style = { borderColor: 'silver' };"],
    ['a.ts', "element.style.color = 'red';"],
    ['a.ts', "const c = 'hsl(0 100% 50%)';"],
    ['a.svg', '<svg><path fill="black"/></svg>'],
    ['a.svg', '<svg><path style="stroke: navy"/></svg>'],
    ['a.svg', '<svg><style>.a { fill: teal }</style></svg>'],
    ['index.html', '<body style="background: white"></body>'],
    ['a.css', '.a { color: RGB(1, 2, 3); }'],
    ['a.css', '.a { color: Rgba(1, 2, 3, 0.5); }'],
    ['a.css', '.a { color: HSL(0 100% 50%); }'],
    ['a.css', '.a { color: OKLCH(0.5 0.1 100); }'],
    ['a.css', '.a { color: HWB(0 0% 0%); }'],
    ['a.ts', "context.fillStyle = 'red';"],
    ['a.ts', "context.strokeStyle = 'navy';"],
  ])('%s : %s', (path, content) => {
    expect(findColors(path, content)).not.toEqual([]);
  });

  it.each([
    ['a.css', '.a { white-space: nowrap; }'],
    ['a.css', '.red:hover { color: var(--red-ish); }'],
    ['a.css', ".a { font-family: 'Gold Sans', sans-serif; }"],
    ['a.css', ".a { background: url('black.svg') var(--bg); }"],
    ['a.css', '.a { color: transparent; border-color: currentColor; rotate: calc(tan(45deg)); }'],
    ['a.css', '/* red */ .a { color: var( --text ); }'],
    ['a.css', '.a { background: color-mix(in srgb, var(--brand) 50%, transparent); }'],
    ['a.tsx', "const orange = 'Orange Money'; const A = () => <p>{orange}</p>;"],
    ['a.tsx', 'const A = () => <path fill="none" stroke="currentColor" />;'],
    ['a.tsx', 'const A = (id: string) => <rect fill={`url(#${id})`} />;'],
    ['a.tsx', "const A = () => <p style={{ color: 'var(--text)', whiteSpace: 'pre' }} />;"],
    ['a.ts', "const operator = { name: 'Orange' };"],
    ['a.svg', '<svg><title>Red</title><path fill="none" stroke="currentColor"/></svg>'],
  ])('pas de faux positif, %s : %s', (path, content) => {
    expect(findColors(path, content)).toEqual([]);
  });

  it.each([
    ['a.css', '.a { color: var( --accent); }'],
    ['a.css', '.a{color:var(--accent,var(--text))}'],
    ['a.tsx', "const A = () => <p style={{ color: 'var(--accent)' }} />;"],
  ])('or en texte, %s : %s', (path, content) => {
    expect(usesAccentAsText(path, content)).toBe(true);
  });

  it.each([
    ['a.css', '.a { background-color: var(--accent); color: var(--on-accent); }'],
    ['a.tsx', "const A = () => <p style={{ backgroundColor: 'var(--accent)' }} />;"],
  ])('or en fond, %s : %s', (path, content) => {
    expect(usesAccentAsText(path, content)).toBe(false);
  });
});
