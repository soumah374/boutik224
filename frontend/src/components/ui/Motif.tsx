import { useId } from 'react';
import { useClaimMotif } from '../layout/motifSlot';
import styles from './Motif.module.css';

/** Bande de l'en-tête : chevrons « < » et « > » sur une tuile de 240 de large. */
const BAND = [
  { x: 2, d: -1, soft: true },
  { x: 24, d: -1, soft: true },
  { x: 96, d: 1, soft: true },
  { x: 120, d: 1, soft: true },
  { x: 168, d: 1, soft: false },
  { x: 216, d: 1, soft: false },
] as const;

const chevron = (x: number, d: 1 | -1) =>
  `M${x - 6 * d} 0h${8 * d}L${x + 4 * d} 5L${x + 2 * d} 10h${-8 * d}L${x - 4 * d} 5z`;

/**
 * Motif original de la marque : chevrons, losanges emboîtés et traits. Purement décoratif, donc
 * masqué aux lecteurs d'écran ; à ne jamais placer derrière du texte courant.
 * `band` : bande de 10 px étirée sur la largeur ; `fill` : couvre son conteneur sans se déformer.
 * `frame` : bande de l'en-tête, qui cède sa place à tout autre motif.
 */
export function Motif({
  variant = 'band',
  frame = false,
}: {
  variant?: 'band' | 'fill';
  frame?: boolean;
}) {
  useClaimMotif(!frame);
  const id = `motif-${useId().replace(/:/g, '')}`;
  const band = variant === 'band';
  return (
    <svg
      className={band ? styles.band : styles.fill}
      viewBox={band ? '0 0 480 10' : '0 0 240 120'}
      preserveAspectRatio={band ? 'none' : 'xMidYMid slice'}
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <pattern id={id} width="240" height={band ? 10 : 120} patternUnits="userSpaceOnUse">
          {band ? (
            BAND.map(({ x, d, soft }) => (
              <path
                key={x}
                data-shape="chevron"
                className={soft ? styles.soft : styles.strong}
                d={chevron(x, d)}
              />
            ))
          ) : (
            <>
              <g className={styles.strongLine}>
                <path data-shape="chevron" d="M60 24 96 60 60 96" />
                <path data-shape="chevron" d="M24 36 48 60 24 84" />
              </g>
              <g className={styles.softLine}>
                <path data-shape="lozenge" d="M120 60 180 0l60 60-60 60z" />
                <path data-shape="lozenge" d="M144 60 180 24l36 36-36 36z" />
              </g>
              <path
                data-shape="stroke"
                className={styles.faint}
                d="M84 10h72v6H84zm0 94h72v6H84z"
              />
            </>
          )}
        </pattern>
      </defs>
      <rect className={styles.ground} width="100%" height="100%" />
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}
