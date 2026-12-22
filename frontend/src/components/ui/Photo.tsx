import { useState } from 'react';
import { Motif } from './Motif';
import styles from './Photo.module.css';

export interface PhotoSource {
  src: string;
  srcSet?: string;
  alt: string;
}

/** Photo chargée à la demande ; absente ou introuvable, le motif prend sa place. */
export function Photo({ image, sizes }: { image?: PhotoSource; sizes: string }) {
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
      ) : (
        <Motif variant="fill" />
      )}
    </div>
  );
}
