import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { Motif } from './Motif';
import styles from './Panels.module.css';

/** Carte à bande de motif : pictogramme, titre de la page et quelques mots. */
export function PanelMessage({
  icon: Icon,
  title,
  children,
}: {
  icon: LucideIcon;
  title?: string | undefined;
  children: ReactNode;
}) {
  return (
    <div className={styles.message}>
      <Motif />
      <div className={styles.messageBody}>
        <span className={styles.square}>
          <Icon size={26} />
        </span>
        {title && <h1>{title}</h1>}
        {children}
      </div>
    </div>
  );
}
