import { useId } from 'react';
import { useClaimMotif } from '../layout/motifSlot';
import styles from './Motif.module.css';

/**
 * Motif original de la marque : losange, chevrons et traits répétés. Purement décoratif, donc
 * masqué aux lecteurs d'écran ; à ne jamais placer derrière du texte courant.
 * `band` : bande de 10 px ; `fill` : couvre son conteneur.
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
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <pattern id={id} width="40" height="10" patternUnits="userSpaceOnUse">
          <path data-shape="lozenge" className={styles.lozenge} d="M1 5 6 1l5 4-5 4z" />
          <path data-shape="chevron" className={styles.chevron} d="m14 1 4 4-4 4m6-8 4 4-4 4" />
          <path data-shape="stroke" className={styles.stroke} d="M29 1v8m4-8v8m4-8v8" />
        </pattern>
      </defs>
      <rect className={styles.ground} width="100%" height="100%" />
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}
