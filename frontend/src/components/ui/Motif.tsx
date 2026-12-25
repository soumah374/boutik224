import { useId } from 'react';
import { useClaimMotif } from '../layout/motifSlot';
import styles from './Motif.module.css';

/**
 * Échelle du dessin (48 × 24). La bande fait 12 px (Motif.module.css) : il y tient entier. Le grand
 * format garde la même taille sur tous les écrans, sans être recadré.
 */
const SCALE = { band: 0.5, fill: 2, border: 0.5 };
const BAND = 12;

/** Bandes du cadre : chacune reprend le dessin depuis son bord, pour n'en couper aucun. */
const SIDES = {
  left: { width: BAND, height: '100%' },
  right: { x: '100%', shift: [-BAND, 0], width: BAND, height: '100%' },
  top: { width: '100%', height: BAND },
  bottom: { y: '100%', shift: [0, -BAND], width: '100%', height: BAND },
} as const;

/**
 * Motif original de la marque : losanges à cœur d'or et doubles chevrons. Purement décoratif, donc
 * masqué aux lecteurs d'écran ; à ne jamais placer derrière du texte courant.
 * `band` : bande de 12 px ; `fill` : couvre son conteneur ; `border` : cadre de 12 px autour de lui.
 * `frame` : bande de l'en-tête, qui cède sa place à tout autre motif.
 */
export function Motif({
  variant = 'band',
  frame = false,
}: {
  variant?: 'band' | 'fill' | 'border';
  frame?: boolean;
}) {
  useClaimMotif(!frame);
  const id = `motif-${useId().replace(/:/g, '')}`;
  return (
    <svg className={styles[variant]} aria-hidden="true" focusable="false">
      <defs>
        <pattern
          id={id}
          width="48"
          height="24"
          patternUnits="userSpaceOnUse"
          patternTransform={`scale(${SCALE[variant]})`}
        >
          <path data-shape="lozenge" className={styles.line} d="M12 3 21 12 12 21 3 12Z" />
          <path data-shape="heart" className={styles.heart} d="M12 8 16 12 12 16 8 12Z" />
          <path
            data-shape="chevron"
            className={styles.line}
            d="M27 4 35 12 27 20M34 4 42 12 34 20"
          />
        </pattern>
      </defs>
      {variant === 'border' ? (
        Object.entries(SIDES).map(([side, { width, height, ...at }]) => (
          <svg key={side} data-side={side} x={'x' in at ? at.x : 0} y={'y' in at ? at.y : 0}>
            <g transform={'shift' in at ? `translate(${at.shift.join(' ')})` : undefined}>
              <rect className={styles.ground} width={width} height={height} />
              <rect width={width} height={height} fill={`url(#${id})`} />
            </g>
          </svg>
        ))
      ) : (
        <>
          <rect className={styles.ground} width="100%" height="100%" />
          <rect width="100%" height="100%" fill={`url(#${id})`} />
        </>
      )}
    </svg>
  );
}
