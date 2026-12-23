import { useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { FieldMessage } from './FieldMessage';
import styles from './QrCode.module.css';
import { Skeleton } from './Skeleton';

/** Marge blanche exigée autour du code, en modules. */
const QUIET = 4;

type State = { value: string } & ({ path: string; size: number } | { failed: true });

/** Dessine le QR code de `value`. L'encodeur n'est chargé qu'au premier affichage. */
export function QrCode({ value, label }: { value: string; label: string }) {
  const { t } = useTranslation();
  const [state, setState] = useState<State>();
  const errorId = useId();

  useEffect(() => {
    let current = true;
    import('uqr')
      .then(({ encode }) => {
        const { data, size } = encode(value, { ecc: 'M', border: 0 });
        const path = data
          .flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : '')))
          .join('');
        if (current) setState({ value, path, size });
      })
      .catch(() => {
        if (current) setState({ value, failed: true });
      });
    return () => {
      current = false;
    };
  }, [value]);

  if (!state || state.value !== value) {
    return (
      <div className={styles.frame}>
        <Skeleton lines={4} />
      </div>
    );
  }
  if ('failed' in state) {
    return (
      <div role="alert" className={styles.frame}>
        <FieldMessage id={errorId} error={t('ui.qr.error')} announce={false} />
      </div>
    );
  }
  const box = state.size + 2 * QUIET;
  return (
    <svg
      className={styles.code}
      role="img"
      aria-label={label}
      viewBox={`${-QUIET} ${-QUIET} ${box} ${box}`}
      shapeRendering="crispEdges"
    >
      <rect className={styles.ground} x={-QUIET} y={-QUIET} width={box} height={box} />
      <path className={styles.modules} d={state.path} />
    </svg>
  );
}
