import { useId } from 'react';
import { useClaimMotif } from '../layout/motifSlot';
import styles from './Motif.module.css';

/** Hauteur de la bande, en pixels (aussi dans Motif.module.css), et du dessin qui s'y répète. */
const BAND = 12;
const BAND_TILE = 24;

/** Bande : le dessin entier tient dans la hauteur et se répète, quelle que soit la largeur. */
function Band({ id }: { id: string }) {
  return (
    <svg className={styles.band} width="100%" height={BAND} aria-hidden="true" focusable="false">
      <defs>
        <pattern
          id={id}
          width="48"
          height={BAND_TILE}
          patternUnits="userSpaceOnUse"
          patternTransform={`scale(${BAND / BAND_TILE})`}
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
      <rect className={styles.ground} width="100%" height="100%" />
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}

/**
 * Motif original de la marque : losanges, chevrons et traits. Purement décoratif, donc masqué aux
 * lecteurs d'écran ; à ne jamais placer derrière du texte courant.
 * `band` : bande de 12 px ; `fill` : couvre son conteneur, sans déformation.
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
  if (variant === 'band') return <Band id={id} />;
  return (
    <svg
      className={styles.fill}
      viewBox="0 0 160 40"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <pattern id={id} width="80" height="40" patternUnits="userSpaceOnUse">
          <path
            data-shape="lozenge"
            className={styles.lozenge}
            d="M0 20 20 0l20 20-20 20zM8 20 20 8l12 12-12 12z"
          />
          <path
            data-shape="chevron"
            className={styles.chevron}
            d="m44 8 12 12-12 12m16-24 12 12-12 12"
          />
          <path
            data-shape="stroke"
            className={styles.stroke}
            d="M0 4h12M0 36h12M68 4h12M68 36h12"
          />
        </pattern>
      </defs>
      <rect className={styles.ground} width="100%" height="100%" />
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}
