import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Photo } from '../../components/ui/Photo';
import styles from './Realizations.module.css';

/** La section « Réalisations » : son titre, puis ce que l'état du chargement permet de montrer. */
export function RealizationSection({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <section className={styles.section} aria-labelledby={id}>
      <h2 id={id}>{t('publicShop.realizations')}</h2>
      {children}
    </section>
  );
}

export interface RealizationCard {
  id: number;
  caption: string;
  src?: string;
  srcSet?: string;
}

/** Les cartes du modèle, une photo et sa légende. Sans photo : le pictogramme du métier. */
export function RealizationCards({ items, icon }: { items: RealizationCard[]; icon: ReactNode }) {
  const { t } = useTranslation();
  return (
    <ul className={styles.cards}>
      {items.map(({ id, caption, src, srcSet }, index) => (
        <li key={id}>
          <Photo
            // La légende est lue juste après : le nom de l'image ne la répète pas.
            {...(src && {
              image: {
                src,
                ...(srcSet && { srcSet }),
                alt: t('publicShop.realization', { n: index + 1 }),
              },
            })}
            sizes="(min-width: 1280px) 380px, (min-width: 900px) 33vw, (min-width: 600px) 50vw, 100vw"
            placeholderIcon={icon}
          />
          {caption && <p>{caption}</p>}
        </li>
      ))}
    </ul>
  );
}
