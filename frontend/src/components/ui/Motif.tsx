import { useId } from 'react';
import { useClaimMotif } from '../layout/motifSlot';
import styles from './Motif.module.css';

/**
 * Motif original de la marque : losanges emboîtés, chevrons et traits. Purement décoratif, donc
 * masqué aux lecteurs d'écran ; à ne jamais placer derrière du texte courant.
 * `band` : bande de 10 px ; `fill` : couvre son conteneur. Le même dessin, jamais déformé.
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
  return (
    <svg
      className={variant === 'band' ? styles.band : styles.fill}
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
