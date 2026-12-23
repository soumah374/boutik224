import { Camera } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Motif } from './Motif';
import styles from './Photo.module.css';

export interface PhotoSource {
  src: string;
  srcSet?: string;
  alt: string;
}

/** Photo chargée à la demande ; absente ou introuvable, un emplacement neutre prend sa place. */
export function Photo({
  image,
  sizes,
  placeholderIcon,
}: {
  image?: PhotoSource;
  sizes: string;
  /** Pictogramme du métier : remplace l'appareil photo et la bande, pour les listes. */
  placeholderIcon?: ReactNode;
}) {
  const [failed, setFailed] = useState<string>();
  return (
    <div className={styles.frame}>
      {image && failed !== image.src ? (
        <img
          className={styles.image}
          src={image.src}
          srcSet={image.srcSet}
          sizes={sizes}
          alt={image.alt}
          loading="lazy"
          decoding="async"
          onError={() => setFailed(image.src)}
        />
      ) : placeholderIcon ? (
        <div className={styles.featured}>
          <span className={styles.disc}>{placeholderIcon}</span>
        </div>
      ) : (
        // Emplacement neutre : le motif en simple bande, pour ne pas concurrencer les textes.
        <div className={styles.placeholder}>
          <Camera size={40} />
          <Motif />
        </div>
      )}
    </div>
  );
}
