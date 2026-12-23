import { Link } from 'react-router-dom';
import { BRAND_NAME } from '../../config/brand';
import { Motif } from '../ui/Motif';
import styles from './AppShell.module.css';

/** Enseigne de la marque, soulignée de la bande de motif tant que l'écran n'en montre pas d'autre. */
export function AppHeader({ band }: { band: boolean }) {
  return (
    <header className={styles.header}>
      <div className={styles.sign}>
        <Link className={styles.brand} to="/">
          {BRAND_NAME}
        </Link>
      </div>
      {band && <Motif frame />}
    </header>
  );
}
